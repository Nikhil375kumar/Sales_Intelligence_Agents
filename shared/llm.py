"""Groq chat completions for both copilots. Never log credentials or raw responses."""

import os
import time
from threading import Lock
from typing import TypeVar

import requests
from pydantic import BaseModel, ValidationError

from config import MODEL, groq_api_key
from shared.logger import step

T = TypeVar("T", bound=BaseModel)
URL = "https://api.groq.com/openai/v1/chat/completions"
# Public list prices per million tokens, not actual free-plan charges.
RATES = {"openai/gpt-oss-120b": (0.33, 0.71), "openai/gpt-oss-20b": (0.17, 0.36)}


class GroqError(RuntimeError):
    """Safe to display without exposing model inputs."""


class GroqUnavailable(GroqError):
    """Stop batch processing on service or account failures."""


class RequestPacer:
    """Space request starts across Streamlit sessions in this process."""

    def __init__(self, rpm: int):
        if rpm < 0:
            raise ValueError("SIA_GROQ_RPM must be zero or a positive integer.")
        self.interval = 60 / rpm if rpm else 0
        self.next_request = 0.0
        self.lock = Lock()

    def wait(self):
        if self.interval:
            with self.lock:
                delay = self.next_request - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                self.next_request = time.monotonic() + self.interval


_pacer = RequestPacer(int(os.getenv("SIA_GROQ_RPM", "0")))


def _request(session, payload, event):
    for attempt in range(2):
        _pacer.wait()
        event["attempts"] = attempt + 1
        try:
            response = session.post(
                URL, json=payload, timeout=(8, 100), allow_redirects=False
            )
        except requests.RequestException:
            raise GroqUnavailable(
                "Cannot reach Groq. Check your internet connection and try again."
            ) from None
        status = response.status_code
        if status == 200:
            return response
        if status in (401, 403):
            raise GroqUnavailable(
                "Groq denied access. Check your key and model permissions, then restart."
            )
        if status == 429:
            try:
                wait = float(response.headers.get("retry-after", "0"))
            except ValueError:
                wait = 0
            if not attempt and 0 < wait <= 60:
                time.sleep(wait)
                continue
            raise GroqUnavailable(
                "Groq rate limit reached. Check your free-plan limits and retry later."
            )
        if status == 413:
            raise GroqError(
                "Groq rejected the request size. Reduce the input or token budget."
            )
        raise GroqUnavailable(
            f"Groq request failed (HTTP {status}). Check model, schema and service status."
        )


def ask(
    system: str,
    text: str,
    schema: type[T],
    model: str = MODEL,
    *,
    retry_fields: bool = False,
) -> T:
    """Request a strict JSON object and independently validate it locally."""
    try:
        key = groq_api_key()
    except ValueError as exc:
        raise GroqUnavailable(str(exc)) from None
    if model not in RATES:
        raise GroqUnavailable("Choose a supported GPT-OSS model in GROQ_MODEL.")
    spec = schema.model_json_schema()
    # Keep string length constraints in local Pydantic validation for portability.
    limits = {}
    for name, field in spec["properties"].items():
        if "maxLength" in field:
            limits[name] = field.pop("maxLength")
    if limits:
        system += "\nMaximum characters per field: " + ", ".join(
            f"{name}={limit}" for name, limit in limits.items()
        )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": text},
        ],
        "temperature": 0,
        "reasoning_effort": "low",
        "max_completion_tokens": 2048,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": schema.__name__,
                "strict": True,
                "schema": spec,
            },
        },
    }
    try:
        return _complete(key, payload, schema)
    except _InvalidFields as exc:
        if not retry_fields:
            raise
        feedback = str(exc)
    payload["messages"][0]["content"] += (
        "\nGenerate a fresh answer from the same source. Correct these errors: "
        + feedback
    )
    try:
        return _complete(key, payload, schema)
    except _InvalidFields as exc:
        raise GroqError(f"After one correction attempt: {exc}") from None


class _InvalidFields(GroqError):
    """A completed answer failed the local schema check."""


def _complete(key: str, payload: dict, schema: type[T]) -> T:
    model = payload["model"]
    with step("structured inference", model) as event, requests.Session() as session:
        session.trust_env = False
        session.headers["Authorization"] = f"Bearer {key}"
        response = _request(session, payload, event)
        stage = "response JSON"
        try:
            body = response.json()
            usage = body.get("usage")
            if not isinstance(usage, dict):
                usage = {}
            prompt, output = usage.get("prompt_tokens"), usage.get("completion_tokens")
            if isinstance(prompt, int) and isinstance(output, int):
                a, b = RATES[model]
                event.update(
                    input_tokens=prompt,
                    output_tokens=output,
                    estimated_list_cost_usd=round(
                        (prompt * a + output * b) / 1_000_000, 9
                    ),
                )
            stage = "choices[0]"
            choice = body["choices"][0]
            stage = "finish reason"
            if choice["finish_reason"] != "stop":
                raise GroqError(
                    "Groq did not finish the structured response. No result was accepted."
                )
            stage = "message content"
            content = choice["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError
        except (KeyError, ValueError, TypeError, IndexError, AttributeError):
            event["invalid_stage"] = stage
            raise GroqError(
                f"Groq response has missing or invalid {stage}. No result accepted."
            ) from None
        try:
            return schema.model_validate_json(content)
        except ValidationError as exc:
            issues = []
            for error in exc.errors(include_input=False, include_url=False):
                loc = error["loc"]
                name = loc[0] if loc and loc[0] in schema.model_fields else "response"
                reason = error["type"]
                if reason == "string_too_long":
                    reason = f"exceeds {error['ctx']['max_length']} characters"
                elif reason == "label_too_long":
                    reason = "one label exceeds 120 characters. Separate distinct labels with commas"
                elif reason == "json_invalid":
                    reason = "invalid JSON"
                elif reason == "string_type":
                    reason = "expected text"
                issues.append(f"{name}: {reason}")
            event["validation_errors"] = issues
            raise _InvalidFields(
                "Groq output failed validation. " + "; ".join(issues)
            ) from None
