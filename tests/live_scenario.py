"""Explicit disposable QA run with real models and simulated test principals.

This is an integration fixture, not a publishing command. All writes are
restricted to a new catalog. It cannot approve entries in the app database.
"""

import argparse
import json
import os
import tempfile
import time
from pathlib import Path


def run(sources: list[str], query: str, check_question: str) -> None:
    temp = Path(tempfile.mkdtemp(prefix="sia-integration-"))
    os.environ["SIA_DB"] = str(temp / "qa.db")
    from agent_1_ingestion.human_review import editable
    from agent_1_ingestion.relationship_detector import suggest
    from agent_1_ingestion.workflow import decide, ingest
    from agent_2_discovery.workflow import search
    from config import DB
    from database.db_manager import get, initialize
    from shared.permissions import users

    if DB.parent != temp:
        raise RuntimeError("QA requires a clean interpreter and isolated database")
    print("Isolated QA database", DB, flush=True)
    directory = users()
    admin = next(k for k, v in directory.items() if "content-admins" in v["groups"])
    rep = next(k for k, v in directory.items() if "content-admins" not in v["groups"])
    initialize()
    start = time.perf_counter()
    for source in sources:
        entries = ingest(admin, source)
        for entry in entries:
            if entry["status"] != "pending":
                raise RuntimeError(entry)
            key = entry["id"]
            row = get(admin, key)
            draft = row["draft"]
            form = editable(draft)
            # Internal-only fixture grant for a controlled test of the approval boundary.
            form["common"]["access_level"] = "internal"
            form["links"] = suggest(draft)
            print(key, form["common"]["title"], form["links"], flush=True)
            decide(admin, key, row["revision"], form)
        if not all(e["status"] == "unchanged" for e in ingest(admin, source)):
            raise AssertionError("Unexpected second pass")
    for n, q in enumerate((query, check_question)):
        result = search(rep, q)
        (temp / f"result{n}.json").write_text(
            json.dumps(result, indent=2), encoding="utf8"
        )
        print(
            result["filters"],
            "no_match",
            result["no_match"],
            [(r["title"], len(r["related"])) for r in result["results"]],
            flush=True,
        )
    print("Elapsed seconds", round(time.perf_counter() - start, 2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--source", action="append", required=True)
    p.add_argument("--query", required=True)
    p.add_argument("--unrelated", required=True)
    args = p.parse_args()
    run(args.source, args.query, args.unrelated)
