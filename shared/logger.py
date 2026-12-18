"""Local operational traces omit content, prompts and error payloads."""

import json
import time
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from uuid import uuid4

from config import DB

_trace = ContextVar("trace", default="")


@contextmanager
def step(name: str, tool: str):
    start = time.perf_counter()
    token = _trace.set(_trace.get() or uuid4().hex)
    event = {
        "trace": _trace.get(),
        "timestamp": time.time(),
        "stage": name,
        "tool": tool,
        "input_tokens": None,
        "output_tokens": None,
        "api_cost_usd": None if name == "structured inference" else 0,
    }
    try:
        yield event
    except Exception as exc:
        event["error"] = type(exc).__name__
        raise
    finally:
        event["ms"] = round(1000 * (time.perf_counter() - start), 2)
        _trace.reset(token)
        DB.parent.mkdir(parents=True, exist_ok=True)
        with DB.with_suffix(".jsonl").open("a", encoding="utf8") as f:
            f.write(json.dumps(event) + "\n")


def traced(tool):
    def wrap(fn):
        @wraps(fn)
        def call(*args, **kwargs):
            with step(fn.__name__, tool):
                return fn(*args, **kwargs)

        return call

    return wrap
