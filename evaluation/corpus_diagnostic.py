"""Offline text-index diagnostic. Emits only aggregates, never results.

Score raw extraction independently of LLM drafts and reviewer decisions.
No writes to the application database. This is not an authorized search API.
"""

import csv
import json
import sqlite3
from pathlib import Path

import numpy as np

from agent_1_ingestion.crawler import paths, read
from agent_2_discovery.retrieval.keyword_search import keyword
from config import CORPUS, CROSS, HOME, PACK
from evaluation.metrics import average, score
from shared.embeddings import infer, passages


def build(db: sqlite3.Connection) -> dict:
    db.execute(
        "CREATE VIRTUAL TABLE terms USING fts5(asset UNINDEXED,body,tokenize='porter unicode61')"
    )
    vectors = {}
    for path in paths():
        data = read(path)
        source = path.relative_to(CORPUS.resolve()).as_posix()
        text = path.name + " " + " ".join(data["evidence"].values())
        vectors[source] = infer(passages(text))
        db.execute("INSERT INTO terms VALUES(?,?)", (source, text))
    return vectors


def predict(db, vectors: dict, query: str) -> dict:
    first = keyword(db, query, set(vectors))
    q = infer([query])[0]
    second = sorted(vectors, key=lambda k: float(np.max(vectors[k] @ q)), reverse=True)
    fusion = {}
    for order in (first, second):
        for rank, key in enumerate(order, 1):
            fusion[key] = fusion.get(key, 0) + 1 / (60 + rank)
    candidates = sorted(fusion, key=fusion.get, reverse=True)[:10]
    pairs = [
        (query, db.execute("SELECT body FROM terms WHERE asset=?", (k,)).fetchone()[0])
        for k in candidates
    ]
    scores = infer(pairs, CROSS)
    return {
        "RRF + cross": [
            key for _, key in sorted(zip(scores, candidates), reverse=True)
        ][:5],
        "BM25": first[:5],
        "MiniLM": second[:5],
        "RRF": sorted(fusion, key=fusion.get, reverse=True)[:5],
    }


def run():
    with sqlite3.connect(":memory:") as db:
        vectors = build(db)
        gold = PACK / "gold"
        questions = json.loads((gold / "queries.json").read_text(encoding="utf8"))
        predictions = [predict(db, vectors, q["query"]) for q in questions]
    with (gold / "manifest.csv").open(encoding="utf-8-sig") as f:
        mapping = {
            Path(row["local_path"]).relative_to("corpus").as_posix(): row["asset_id"]
            for row in csv.DictReader(f)
        }
    report = {
        "sources": len(vectors),
        "questions": len(questions),
        "graded": sum(bool(q["relevant"]) for q in questions),
    }
    for method in predictions[0]:
        scores = []
        for q, outputs in zip(questions, predictions):
            ids = [mapping.get(item) for item in outputs[method]]
            scores.append(score(ids, q["relevant"]))
        report[method] = {
            k: average(s[k] for s in scores) for k in ("ndcg5", "recall5")
        }
    print(json.dumps(report, indent=2))
    (HOME / "diagnostic-cross.json").write_text(
        json.dumps(report, indent=2), encoding="utf8"
    )


if __name__ == "__main__":
    run()
