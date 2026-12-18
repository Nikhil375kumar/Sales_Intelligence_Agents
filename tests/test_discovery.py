import sqlite3

from agent_2_discovery.result_processor import diverse
from agent_2_discovery.retrieval.keyword_search import keyword


def test_unsupported_filters():
    from agent_2_discovery.query_understanding import validate_filters
    from agent_2_discovery.schemas import Intent

    parsed = Intent(
        topic="energy",
        industry="",
        persona="",
        region="",
        solution_area="",
        required_type="deck",
        required_purpose="Case Study",
    )
    checked = validate_filters("renewable energy", parsed)
    assert checked.required_type == checked.required_purpose == ""
    checked.required_purpose = "meeting"
    assert not validate_filters("meeting a CTO", checked).required_purpose


def test_versions():
    rows = {
        k: {
            "common": {"asset_type": "deck", "title": k, "status": "current"},
            "business_context": {"asset_purpose": "pitch"},
        }
        for k in ["old", "new", "another"]
    }
    assert diverse(list(rows), rows, [("new", "SUPERSEDES", "old")]) == [
        "new",
        "another",
    ]


def test_fts():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE VIRTUAL TABLE terms USING fts5(asset UNINDEXED,body)")
    db.executemany("INSERT INTO terms VALUES(?,?)", [("a", "earth"), ("b", "earth")])
    assert keyword(db, "earth", {"b"}) == ["b"]


def test_search_terms_exclude_request_filler():
    from agent_2_discovery.retrieval.keyword_search import search_terms

    assert search_terms("Do we have any about fraud in banking?") == {
        "fraud",
        "banking",
    }


def test_partial_requires_topic_evidence(monkeypatch):
    from agent_2_discovery import workflow

    monkeypatch.setattr(workflow, "MIN_SCORE", 0.35)
    items = {
        "deck": {
            "evidence": {"Slide 1": "Case studies about connected vehicles in Europe"}
        }
    }
    near = {"deck": 0.317}
    question = (
        "Do we have any case studies about AI-powered fraud detection in banking?"
    )
    assert workflow.partial_matches(["deck"], items, question, near) == []
    related = "Connected vehicles for fleet safety"
    assert workflow.partial_matches(["deck"], items, related, near) == ["deck"]
    assert workflow.partial_matches(["deck"], items, related, {"deck": 0.1}) == []


def test_weak_single_word_matches_are_filtered():
    from agent_2_discovery.workflow import supported

    query = "What do we have about AI for Insurance Claims?"
    assert not supported(
        {"evidence": {"slide": "Vehicle warranty claims"}}, query, -6.9
    )
    assert supported({"evidence": {"page": "Insurance claims automation"}}, query, 5)
    assert supported({"evidence": {"page": "No exact words"}}, query, 2)


def test_evaluation_separates_availability_from_ranking():
    from evaluation.discovery_evaluation import coverage

    labels = [{"asset_id": k, "grade": 1} for k in "abcde"]
    audit = {
        "permitted": set("abcd"),
        "filtered": set("abc"),
        "candidates": set("ab"),
        "relevant": {"a"},
    }
    row = coverage(labels, ["a"], {k: k for k in "abcde"}, audit, {"d"})
    assert row["available_count"] == 3
    assert row["available_recall5"] == 1 / 3
    assert row["losses"] == {"filtered": 0, "candidates": 1, "relevant": 1}
    assert coverage(labels, [], {}, audit, set())["available_recall5"] is None


def test_late_evidence_and_distinct_files():
    from agent_2_discovery.reranker import passage
    from agent_2_discovery.workflow import supported

    item = {
        "common": {"title": "Overview", "asset_type": "pdf", "status": "current"},
        "business_context": {
            "asset_purpose": "Report",
            "industry": "",
            "persona": "",
            "solution_area": "",
        },
        "evidence": {"one": "intro " * 500 + "railway", "two": "maintenance"},
    }
    assert "railway" in passage(item, "railway maintenance")
    assert supported(item, "railway maintenance", -1)
    assert diverse(["x", "y"], {"x": item, "y": item}, []) == ["x", "y"]


def test_explicit_project_reference_without_engagement():
    from agent_1_ingestion.relationship_detector import proposals

    deck = {
        "common": {"asset_type": "deck", "er_number": "", "asset_id": "d"},
        "evidence": {"p": "Use sensor-stream."},
    }
    repo = {
        "common": {
            "asset_type": "repo",
            "er_number": "",
            "asset_id": "r",
            "file_name": "sensor-stream",
        }
    }
    assert proposals(deck, [repo]) == [
        {"source": "d", "relation": "REFERENCES", "target": "r"}
    ]
    deck["evidence"]["p"] = "sensor-stream-old"
    assert not proposals(deck, [repo])


def test_label_normalization_and_pacing(monkeypatch):
    from agent_1_ingestion.metadata_generator import unique_labels
    from shared import llm

    assert unique_labels(" Retail, retail; Public sector") == "Retail, Public sector"
    waits = []
    monkeypatch.setattr(llm.time, "monotonic", lambda: 100)
    monkeypatch.setattr(llm.time, "sleep", waits.append)
    pacer = llm.RequestPacer(10)
    pacer.wait()
    pacer.wait()
    assert waits == [6]
