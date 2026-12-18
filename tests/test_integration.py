"""Run live model tests explicitly with SIA_LIVE=1. No production approvals."""

import os

import pytest

from agent_1_ingestion import workflow
from agent_1_ingestion.crawler import paths
from agent_1_ingestion.human_review import editable
from agent_2_discovery.workflow import search
from config import CORPUS
from database import db_manager as db
from shared.permissions import users


@pytest.mark.skipif(os.getenv("SIA_LIVE") != "1", reason="Requires Groq and local embeddings")
def test_groq_round_trip(tmp_path, monkeypatch):
    for module in (workflow, db):
        monkeypatch.setattr(module, "DB", tmp_path / "test.db")
    db.initialize()
    manager = next(k for k, v in users().items() if "content-admins" in v["groups"])
    rep = next(k for k, v in users().items() if "content-admins" not in v["groups"])
    path = next(p for p in paths() if p.is_dir())
    source = str(path.relative_to(CORPUS))
    result = workflow.ingest(manager, source)[0]
    assert result["status"] == "pending", result
    key = result["id"]
    form = editable(db.get(manager, key)["draft"])
    form["common"].update(
        title=path.name, access_level="client_confidential", allowed_groups=[]
    )
    with pytest.raises(PermissionError):
        workflow.decide(rep, key, 1, form)
    workflow.decide(manager, key, 1, form)
    assert workflow.ingest(manager, source)[0]["status"] == "unchanged"
    query = path.name.replace("-", " ")
    assert search(manager, query)["results"][0]["id"] == key
    hidden = search(rep, query)
    assert not hidden["results"] and not hidden["partial"]
