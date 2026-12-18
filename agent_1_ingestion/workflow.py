"""Checkpoint ingestion before review. Validation and commit happen on resume."""

import json
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from config import CORPUS, DB
from database.db_manager import catalog, connect, get, withdraw, withdraw_in_transaction
from shared.llm import GroqUnavailable
from shared.logger import step, traced
from shared.models import Decision
from shared.permissions import admin

from .committer import commit
from .crawler import fingerprint, read, select
from .human_review import validate
from .metadata_generator import DRAFT_VERSION, generate
from .relationship_detector import suggest


class State(TypedDict, total=False):
    path: str
    sha: str
    revision: int
    record: dict
    draft: dict
    key: str
    actor: str
    decision: dict
    replace_approved: bool


def extract(s: State) -> dict:
    with step("extract", "local parser"):
        return {"record": read(Path(s["path"]))}


def draft(s: State) -> dict:
    data = generate(s["record"])
    data["links"] = suggest(data)
    return {"key": data["common"]["asset_id"], "draft": data}


@traced("SQLite draft")
def stage(s: State) -> dict:
    if fingerprint(Path(s["path"])) != s["sha"]:
        raise ValueError("Source changed during extraction")
    with connect(True) as db:
        if s.get("replace_approved"):
            withdraw_in_transaction(db, s["actor"], s["key"], s["revision"] - 1)
        db.execute(
            """INSERT INTO assets(id,path,fingerprint,status,draft,revision) VALUES(?,?,?,'pending',?,?)
        ON CONFLICT(id) DO UPDATE SET status='pending',draft=excluded.draft,revision=excluded.revision,
        fingerprint=excluded.fingerprint,published=NULL,updated=CURRENT_TIMESTAMP WHERE assets.revision<excluded.revision""",
            (
                s["key"],
                str(Path(s["path"]).relative_to(CORPUS.resolve())),
                s["sha"],
                json.dumps(s["draft"]),
                s["revision"],
            ),
        )
    return {"key": s["key"]}


def review(s: State) -> dict:
    return interrupt({"id": s["key"], "revision": s["revision"]})


def publish(s: State) -> dict:
    commit(s["actor"], s["key"], s["revision"], Decision.model_validate(s["decision"]))
    return {"key": s["key"]}


def graph(checkpoint):
    g = StateGraph(State)
    prev = START
    for node in [extract, draft, stage, review, publish]:
        g.add_node(node)
        g.add_edge(prev, node.__name__)
        prev = node.__name__
    g.add_edge(prev, END)
    return g.compile(checkpointer=checkpoint)


def execute(thread: str, value):
    with SqliteSaver.from_conn_string(str(DB.with_suffix(".checkpoints.db"))) as saver:
        return graph(saver).invoke(value, {"configurable": {"thread_id": thread}})


@traced("LangGraph")
def ingest(actor: str, source: str = "", force: bool = False) -> list[dict]:
    admin(actor)
    results = []
    selected = list(select(source))
    if not source and selected:
        sources = {str(p.relative_to(CORPUS.resolve())) for p in selected}
        for row in catalog(actor, "approved"):
            if row["path"] not in sources:
                withdraw(actor, row["id"], row["revision"])
                results.append(
                    {"path": row["path"], "id": row["id"], "status": "withdrawn"}
                )
    for path in selected:
        rel = str(path.relative_to(CORPUS.resolve()))
        try:
            sha = fingerprint(path)
            with connect() as db:
                row = db.execute("SELECT * FROM assets WHERE path=?", (rel,)).fetchone()
            outdated = (
                row is not None
                and row["status"] == "pending"
                and json.loads(row["draft"]).get("draft_version", 1) < DRAFT_VERSION
            )
            if row and row["fingerprint"] == sha and not force and not outdated:
                results.append({"path": rel, "id": row["id"], "status": "unchanged"})
                continue
            revision = row["revision"] + 1 if row else 1
            if row and row["status"] == "approved" and row["fingerprint"] != sha:
                withdraw(actor, row["id"], row["revision"])
            out = execute(
                f"{rel}:{revision}",
                {
                    "path": str(path),
                    "sha": sha,
                    "revision": revision,
                    "actor": actor,
                    "replace_approved": bool(
                        row
                        and row["status"] == "approved"
                        and row["fingerprint"] == sha
                    ),
                },
            )
            results.append({"path": rel, "id": out["key"], "status": "pending"})
        except GroqUnavailable as exc:
            results.append(
                {
                    "path": rel,
                    "status": "error",
                    "error": f"{exc} Scan stopped. Resubmit to resume.",
                }
            )
            break
        except Exception as exc:  # noqa: BLE001 - isolate third-party parser failures per asset
            results.append({"path": rel, "status": "error", "error": str(exc)})
    if not results:
        raise ValueError("No matching sources in corpus")
    return results


@traced("LangGraph review")
def decide(actor: str, key: str, revision: int, form: dict) -> None:
    admin(actor)
    row = get(actor, key)
    if row["status"] != "pending" or row["revision"] != revision:
        raise ValueError("Stale review")
    decision = Decision.model_validate(form)
    validate(row["draft"], decision)
    if (
        decision.action == "approve"
        and fingerprint(CORPUS / row["path"]) != row["fingerprint"]
    ):
        raise ValueError("Re-ingest changed source first")
    execute(
        f"{row['path']}:{revision}", Command(resume={"actor": actor, "decision": form})
    )
    if get(actor, key)["status"] == "pending":
        raise RuntimeError("Workflow did not publish. Check checkpoint state.")
