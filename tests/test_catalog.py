"""Exercise publish and retrieval on isolated, hand-authored test records."""

import json

import pytest

from agent_1_ingestion.committer import commit
from agent_1_ingestion.crawler import fingerprint, paths, read
from agent_1_ingestion.human_review import editable
from agent_1_ingestion.workflow import stage
from agent_2_discovery.schemas import Intent
from agent_2_discovery.workflow import METHODS, search
from database import db_manager as db
from evaluation.metrics import score
from shared.models import Decision
from shared.permissions import users


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB", tmp_path / "index.db")
    db.initialize()
    directory = users()
    manager = next(k for k, v in directory.items() if "content-admins" in v["groups"])
    rep = next(k for k, v in directory.items() if "content-admins" not in v["groups"])
    return manager, rep


def submit(path):
    data = read(path)
    data["common"].update(
        title=path.stem, status="current", access_level="", allowed_groups=[]
    )
    data.update(
        business_context={
            "asset_purpose": "Technical material",
            "industry": "",
            "persona": "",
            "solution_area": "",
        },
        links=[],
    )
    key = data["common"]["asset_id"]
    stage(
        {
            "path": str(path),
            "key": key,
            "sha": fingerprint(path),
            "draft": data,
            "revision": 1,
        }
    )
    return key, editable(data)


def test_commit_and_search(catalog):
    manager, rep = catalog
    source = next(p for p in paths() if p.is_dir())
    key, form = submit(source)
    with pytest.raises(ValueError):
        commit(manager, key, 1, Decision(**form))
    form["common"]["access_level"] = "internal"
    commit(manager, key, 1, Decision(**form))
    with pytest.raises(ValueError):
        commit(manager, key, 1, Decision(**form))
    other, private = submit(
        next(p for p in paths() if p.is_file() and p.suffix == ".pptx")
    )
    private["common"]["access_level"] = "client_confidential"
    private["links"] = [
        {"source": other, "relation": "REFERENCES", "target": "missing"}
    ]
    with pytest.raises(ValueError):
        commit(manager, other, 1, Decision(**private))
    assert db.get(manager, other)["status"] == "pending"
    private["links"][0]["target"] = key
    commit(manager, other, 1, Decision(**private))
    query = source.name.replace("-", " ")
    intent = Intent(
        topic=query,
        industry="",
        persona="",
        region="",
        solution_area="",
        required_type="",
        required_purpose="",
    )
    for method in METHODS:
        results = search(rep, query, method, intent=intent)
        assert [r["id"] for r in results["results"]] == [key]
        assert other not in json.dumps(results)
    assert search(manager, query, intent=intent)["results"][0]["related"]
    intent.required_type = "pdf"
    assert search(manager, query, intent=intent)["no_match"]
    with db.connect() as conn:
        assert conn.execute("select count(*) from gaps").fetchone()[0] == 1
        assert conn.execute("select count(*) from edits").fetchone()[0] == 2
    with pytest.raises(PermissionError):
        db.withdraw(rep, key, 1)
    db.withdraw(manager, key, 1)
    assert db.get(manager, key)["status"] == "withdrawn"
    with db.connect() as conn:
        assert conn.execute("select count(*) from links").fetchone()[0] == 0


def test_rejected(catalog):
    manager, _ = catalog
    key, form = submit(next(p for p in paths() if p.is_dir()))
    form["action"] = "reject"
    commit(manager, key, 1, Decision(**form))
    assert db.get(manager, key)["status"] == "rejected"
    with db.connect() as conn:
        assert conn.execute("select count(*) from vectors").fetchone()[0] == 0


def test_metrics():
    labels = [{"asset_id": "a", "grade": 3}, {"asset_id": "b", "grade": 1}]
    assert score(["a", "b"], labels)["ndcg5"] == 1
    assert score(["b"], labels)["recall5"] == 0.5
    assert score([], [])["ndcg5"] is None


def test_repair_link_and_recheck_access(catalog):
    from agent_1_ingestion.relationship_detector import catalog_links, change_link
    from evaluation.report import snapshot_id
    from shared.models import Link

    manager, rep = catalog
    repo = next(p for p in paths() if p.is_dir())
    deck = next(p for p in paths() if p.suffix == ".pptx")
    revisions = {}
    for path, access in [(repo, "client_confidential"), (deck, "internal")]:
        key, form = submit(path)
        revisions[key] = 1
        form["common"].update(access_level=access, er_number="ER-TEST")
        commit(manager, key, 1, Decision(**form))
    saved, proposed = catalog_links(manager)
    assert not saved and len(proposed) == 1
    source, relation, target = next(iter(proposed))
    link = Link(source=source, relation=relation, target=target)
    with pytest.raises(PermissionError):
        change_link(rep, link, revisions, add=True)
    with pytest.raises(ValueError):
        change_link(manager, link, {}, add=True)
    before = snapshot_id()
    change_link(manager, link, revisions, add=True)
    assert snapshot_id() != before
    assert catalog_links(manager) == (proposed, set())
    intent = Intent(**dict.fromkeys(Intent.model_fields, ""))
    question = deck.stem
    result = search(rep, question, "keyword", intent=intent, log_gap=False)
    assert result["results"] and not result["results"][0]["related"]
    change_link(manager, link, revisions, add=False)
    assert snapshot_id() == before
