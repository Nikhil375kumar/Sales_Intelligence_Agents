"""Short SQLite transactions. Keep model inference outside write locks."""

import json
import sqlite3
from contextlib import contextmanager

from config import DB, ROOT
from shared.permissions import admin


@contextmanager
def connect(write=False):
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys=ON")
        if write:
            con.execute("BEGIN IMMEDIATE")
        with con:
            yield con
    finally:
        con.close()


def initialize() -> None:
    with connect() as con:
        con.executescript((ROOT / "database/schema.sql").read_text())


def withdraw(actor: str, key: str, revision: int) -> None:
    """Immediately revoke a publication without waiting on model inference."""
    admin(actor)
    with connect(True) as con:
        withdraw_in_transaction(con, actor, key, revision)


def withdraw_in_transaction(
    con: sqlite3.Connection, actor: str, key: str, revision: int
) -> None:
    """Remove the approved revision and its indexes within the caller's transaction."""
    admin(actor)
    updated = con.execute(
        "UPDATE assets SET status='withdrawn',published=NULL,updated=CURRENT_TIMESTAMP WHERE id=? AND revision=? AND status='approved'",
        (key, revision),
    )
    if updated.rowcount != 1:
        raise ValueError("Select a current approved version")
    con.execute("DELETE FROM terms WHERE asset=?", (key,))
    con.execute("DELETE FROM vectors WHERE asset=?", (key,))
    con.execute("DELETE FROM links WHERE source=? OR target=?", (key, key))
    con.execute(
        "INSERT INTO edits(asset,revision,actor,changes,action) VALUES (?,?,?,?,?)",
        (key, revision, actor, "{}", "withdraw"),
    )


def catalog(actor: str, status: str = "") -> list[dict]:
    admin(actor)
    with connect() as con:
        return [
            dict(row)
            for row in con.execute(
                "SELECT id,path,status,revision FROM assets WHERE (?='' OR status=?) ORDER BY path",
                (status, status),
            )
        ]


def get(actor: str, key: str) -> dict:
    admin(actor)
    with connect() as con:
        row = con.execute("SELECT * FROM assets WHERE id=?", (key,)).fetchone()
        if row is None:
            raise KeyError("Unknown asset")
        return dict(row) | {"draft": json.loads(row["draft"])}
