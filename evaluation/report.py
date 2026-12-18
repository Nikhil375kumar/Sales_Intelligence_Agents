"""Offline scoring boundary. Never import this module from an agent."""

import argparse
import json
from datetime import UTC, datetime
from uuid import uuid4

from agent_2_discovery.workflow import METHODS
from config import DB, MODEL, PACK
from database.db_manager import connect, initialize
from evaluation.experiments import compare
from evaluation.ingestion_evaluation import evaluate, ids
from shared.utils import digest


def run() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--methods", nargs="+", choices=METHODS, default=list(METHODS))
    p.add_argument("--limit", type=int)
    p.add_argument("--ingestion-only", action="store_true")
    a = p.parse_args()
    initialize()
    result = generate(a.methods, a.limit, a.ingestion_only)
    file = DB.with_suffix(".evaluation.json")
    print(result["ingestion"])
    for name, run_ in result.get("retrieval", {}).items():
        print(name, run_["summary"])
    print(file)
    if any(r["summary"]["failures"] for r in result.get("retrieval", {}).values()):
        raise SystemExit(1)


def snapshot_id():
    with connect() as con:
        con.execute("BEGIN")
        rows = [
            tuple(row)
            for row in con.execute(
                "SELECT id,revision,status,fingerprint FROM assets ORDER BY id"
            )
        ]
        links = [
            tuple(row)
            for row in con.execute(
                "SELECT * FROM links ORDER BY source,relation,target"
            )
        ]
    return digest(json.dumps([rows, links]).encode())


def generate(methods=METHODS, limit=None, ingestion_only=False):
    """Evaluate independently of the production retrieval and publication paths."""
    version = snapshot_id()
    gold = PACK / "gold"
    manifest, mapping = ids(gold)
    result = {
        "query_model": MODEL if not ingestion_only else None,
        "expected": len(manifest),
        "ingestion": evaluate(gold, mapping),
    }
    if not ingestion_only:
        if not result["ingestion"]["approved"]:
            raise ValueError("Approve a starter pack asset before retrieval evaluation")
        questions = json.loads((gold / "queries.json").read_text(encoding="utf8"))
        result["retrieval"] = compare(gold, questions[:limit], mapping, methods)
    file = DB.with_suffix(".evaluation.json")
    if snapshot_id() != version:
        raise ValueError("The catalog changed during evaluation. Run it again.")
    result.update(
        snapshot=version,
        evaluated_at=datetime.now(UTC).isoformat(timespec="seconds"),
    )
    temp = file.with_suffix(f".{uuid4().hex}.tmp")
    temp.write_text(json.dumps(result, indent=2), encoding="utf8")
    temp.replace(file)
    return result


if __name__ == "__main__":
    run()
