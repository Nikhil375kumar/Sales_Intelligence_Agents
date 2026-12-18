import json

from config import EMBED
from database.db_manager import connect
from shared.embeddings import infer, passages
from shared.logger import step, traced
from shared.models import Decision
from shared.permissions import admin

from .human_review import changes, validate


def searchable(data: dict) -> str:
    return " ".join(
        [
            data["common"]["title"],
            *data["business_context"].values(),
            data["common"]["er_number"],
            data["common"]["region"],
            json.dumps(data["asset_specific"], ensure_ascii=False),
            *data["evidence"].values(),
        ]
    )


@traced("SQLite transaction")
def commit(actor: str, key: str, revision: int, decision: Decision) -> None:
    admin(actor)
    with connect() as db:
        row = db.execute(
            "SELECT * FROM assets WHERE id=? AND status='pending' AND revision=?",
            (key, revision),
        ).fetchone()
        if not row:
            raise ValueError("Draft changed or already reviewed")
        draft = json.loads(row["draft"])
    data = validate(draft, decision)
    approved = decision.action == "approve"
    if approved:
        with step("embed", EMBED):
            text = searchable(data)
            vector = infer(passages(text))
    with connect(True) as db:
        changed = db.execute(
            "UPDATE assets SET status=?,published=?,reviewer=?,updated=CURRENT_TIMESTAMP WHERE id=? AND revision=? AND status='pending'",
            (
                "approved" if approved else "rejected",
                json.dumps(data) if approved else None,
                actor,
                key,
                revision,
            ),
        )
        if changed.rowcount != 1:
            raise ValueError("Stale approval")
        db.execute(
            "INSERT INTO edits(asset,revision,actor,changes,action) VALUES(?,?,?,?,?)",
            (key, revision, actor, changes(draft, data), decision.action),
        )
        db.execute("DELETE FROM links WHERE source=? OR target=?", (key, key))
        db.execute("DELETE FROM terms WHERE asset=?", (key,))
        db.execute("DELETE FROM vectors WHERE asset=?", (key,))
        if approved:
            for link in decision.links:
                if (
                    db.execute(
                        "SELECT count(*) FROM assets WHERE id IN (?,?) AND status='approved'",
                        (link.source, link.target),
                    ).fetchone()[0]
                    != 2
                ):
                    raise ValueError("Link requires approved endpoints")
                db.execute(
                    "INSERT INTO links VALUES(?,?,?)",
                    (link.source, link.relation, link.target),
                )
            db.execute("INSERT INTO terms VALUES(?,?)", (key, text))
            db.execute(
                "INSERT INTO vectors VALUES(?,?,?)", (key, EMBED, vector.tobytes())
            )
