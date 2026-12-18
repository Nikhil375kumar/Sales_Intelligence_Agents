"""Isolated HTTP contract and failure tests. No remote calls."""

import json
from unittest.mock import Mock

import pytest
import requests

from agent_1_ingestion.schemas import Extraction
from agent_2_discovery.schemas import Intent
from shared import llm, logger


@pytest.fixture
def http(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-only-secret")
    post = Mock()
    monkeypatch.setattr(requests.Session, "post", post)
    return post


def reply(code=200, content="{}", finish="stop"):
    response = Mock(status_code=code, headers={})
    response.json.return_value = {
        "choices": [{"finish_reason": finish, "message": {"content": content}}],
        "usage": {"prompt_tokens": 200, "completion_tokens": 100},
    }
    return response


@pytest.mark.parametrize("schema", [Extraction, Intent])
def test_contract(http, schema):
    values = dict.fromkeys(schema.model_fields, "")
    http.return_value = reply(content=json.dumps(values))
    assert llm.ask("instructions", "private-text", schema).model_dump() == values
    payload = http.call_args.kwargs["json"]
    spec = payload["response_format"]["json_schema"]
    assert spec["strict"] and spec["schema"]["additionalProperties"] is False
    assert set(spec["schema"]["required"]) == set(values)
    assert not http.call_args.kwargs["allow_redirects"]
    trace = logger.DB.with_suffix(".jsonl").read_text()
    assert "private-text" not in trace and "test-only-secret" not in trace
    assert json.loads(trace)["estimated_list_cost_usd"] > 0


@pytest.mark.parametrize("code", [401, 403, 429, 500, 302])
def test_no_leak_or_automatic_switch(http, code):
    http.return_value = reply(code)
    http.return_value.text = "private response"
    with pytest.raises(llm.GroqUnavailable) as error:
        llm.ask("instructions", "query", Intent)
    assert "private" not in str(error.value)
    assert http.call_count == 1


def test_missing_key(http, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    with pytest.raises(llm.GroqUnavailable):
        llm.ask("instructions", "query", Intent)
    http.assert_not_called()


def test_bounded_retry(http, monkeypatch):
    sleep = Mock()
    monkeypatch.setattr(llm.time, "sleep", sleep)
    http.return_value = reply(429)
    http.return_value.headers = {"retry-after": "2"}
    with pytest.raises(llm.GroqUnavailable):
        llm.ask("instructions", "query", Intent)
    sleep.assert_called_once_with(2)
    assert http.call_count == 2


@pytest.mark.parametrize("finish", ["length", "stop"])
def test_invalid_output(http, finish):
    http.return_value = reply(content='{"unexpected":"private"}', finish=finish)
    with pytest.raises(llm.GroqError) as error:
        llm.ask("instructions", "query", Intent)
    assert "private" not in str(error.value)


def test_batch_stops_on_auth_error(http, monkeypatch, tmp_path):
    from agent_1_ingestion import workflow
    from database import db_manager as db
    from shared.permissions import users

    for module in (workflow, db):
        monkeypatch.setattr(module, "DB", tmp_path / "test.db")
    db.initialize()
    manager = next(k for k, v in users().items() if "content-admins" in v["groups"])
    http.return_value = reply(401)
    results = workflow.ingest(manager, "repos")
    assert len(results) == 1 and "Scan stopped" in results[0]["error"]
    assert db.catalog(manager) == []
    assert http.call_count == 1


def test_groq_pipeline_with_isolated_http(http, monkeypatch, tmp_path):
    from agent_1_ingestion import workflow
    from agent_1_ingestion.crawler import paths
    from agent_1_ingestion.human_review import editable
    from agent_2_discovery.workflow import search
    from config import CORPUS
    from database import db_manager as db
    from shared.permissions import users

    for module in (workflow, db):
        monkeypatch.setattr(module, "DB", tmp_path / "test.db")
    db.initialize()
    actor = next(k for k, v in users().items() if "content-admins" in v["groups"])
    path = next(p for p in paths() if p.is_dir())
    source = path.relative_to(CORPUS.resolve()).as_posix()
    metadata = dict.fromkeys(Extraction.model_fields, "")
    metadata.update(title=path.name, asset_purpose="Code accelerator")
    intent = dict.fromkeys(Intent.model_fields, "")
    intent.update(topic=path.name, required_type="repo")
    draft = reply(content=json.dumps(metadata))
    http.side_effect = [draft, reply(content=json.dumps(intent)), reply(401), draft]
    key = workflow.ingest(actor, source)[0]["id"]
    form = editable(db.get(actor, key)["draft"])
    form["common"]["access_level"] = "internal"
    workflow.decide(actor, key, 1, form)
    assert search(actor, path.name + " repository")["results"][0]["id"] == key
    assert workflow.ingest(actor, source, True)[0]["status"] == "error"
    assert db.get(actor, key)["status"] == "approved"
    assert workflow.ingest(actor, source, True)[0]["status"] == "pending"
    with db.connect() as con:
        assert con.execute("SELECT count(*) FROM vectors").fetchone()[0] == 0


def test_correct_long_field_once(http):
    data = dict.fromkeys(Extraction.model_fields, "")
    bad = reply(content=json.dumps(dict(data, persona="private" * 30)))
    http.side_effect = [bad, reply(content=json.dumps(data))]
    assert (
        llm.ask("instructions", "source", Extraction, retry_fields=True).persona == ""
    )
    assert http.call_count == 2
    prompt = http.call_args.kwargs["json"]["messages"][0]["content"]
    assert "persona: one label exceeds 120 characters" in prompt
    assert "private" not in prompt + logger.DB.with_suffix(".jsonl").read_text()


def test_invalid_json_retry_bound(http):
    http.return_value = reply(content="private")
    with pytest.raises(llm.GroqError, match="one correction attempt.*invalid JSON"):
        llm.ask("instructions", "source", Extraction, retry_fields=True)
    assert http.call_count == 2


def test_missing_content_no_retry(http):
    http.return_value = reply(content=None)
    with pytest.raises(llm.GroqError, match="message content"):
        llm.ask("instructions", "source", Extraction, retry_fields=True)
    assert http.call_count == 1


@pytest.mark.parametrize(
    "field",
    [
        "industry",
        "solution_area",
        "persona",
        "frameworks",
        "apis",
        "databases",
        "language",
    ],
)
def test_preserve_long_label_lists(http, field):
    labels = ", ".join(f"Business capability {i}" for i in range(12))
    assert len(labels) > 120
    values = dict.fromkeys(Extraction.model_fields, "")
    values[field] = labels
    http.return_value = reply(content=json.dumps(values))
    result = llm.ask("instructions", "source", Extraction, retry_fields=True)
    assert getattr(result, field) == labels
    assert http.call_count == 1
