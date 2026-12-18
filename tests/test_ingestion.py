import pytest

from agent_1_ingestion.crawler import paths, read
from shared.embeddings import infer


def test_outside():
    with pytest.raises(ValueError):
        paths("..")


def test_embeddings():
    v = infer(["solar energy", "solar energy", "a grocery store"])
    assert v.shape == (3, 384)
    assert v[0] @ v[1] > v[0] @ v[2]


def test_extraction():
    records = [read(p) for p in paths()]
    assert all(r["evidence"] for r in records)
    assert len({r["common"]["asset_id"] for r in records}) == len(records)
    assert {r["common"]["asset_type"] for r in records} == {"pdf", "deck", "repo"}
