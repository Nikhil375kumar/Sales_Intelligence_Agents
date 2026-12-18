"""Propose directed links for human review. Never infer entitlement."""

import json
import re

from database.db_manager import connect
from shared.logger import traced
from shared.models import Link
from shared.permissions import admin
from shared.utils import words


@traced("SQLite + shared engagement")
def suggest(data: dict) -> list[dict]:
    with connect() as con:
        others = [
            json.loads(row[0])
            for row in con.execute(
                "SELECT published FROM assets WHERE status='approved'"
            )
        ]
    return proposals(data, others)


def proposals(data, others):
    c = data["common"]
    er = c["er_number"]
    result = []
    for other in others:
        o = other["common"]
        if c["asset_id"] == o["asset_id"]:
            continue
        if c["asset_type"] == "deck":
            deck, item = data, other
        elif o["asset_type"] == "deck":
            deck, item = other, data
        else:
            continue
        kind = item["common"]["asset_type"]
        first = item["common"]["asset_id"]
        second = deck["common"]["asset_id"]
        cited = (
            kind == "repo"
            and any(
                re.search(
                    r"(?<![\w-])"
                    + re.escape(item["common"]["file_name"])
                    + r"(?![\w-])",
                    text,
                    re.IGNORECASE,
                )
                for text in deck["evidence"].values()
            )
            and bool(item["common"]["file_name"])
        )
        if not cited and (not er or o["er_number"] != er):
            continue
        if kind == "repo":
            if cited:
                relation = "REFERENCES"
                first, second = second, first
            else:
                relation = "IMPLEMENTS"
        elif kind == "pdf" and "case" in words(
            item["business_context"]["asset_purpose"]
        ):
            relation = "CASE_STUDY_OF"
        elif kind == "deck" and c["region"] != o["region"]:
            relation = "VARIANT_OF"
            first, second = c["asset_id"], o["asset_id"]
        else:
            continue
        result.append({"source": first, "relation": relation, "target": second})
    return result


def catalog_links(actor):
    """Find missing links among published files without another model call."""
    admin(actor)
    with connect() as con:
        docs = {
            key: json.loads(body)
            for key, body in con.execute(
                "SELECT id,published FROM assets WHERE status='approved' ORDER BY id"
            )
        }
        saved = {
            tuple(row)
            for row in con.execute("SELECT source,relation,target FROM links")
        }
    proposed = set()
    for data in docs.values():
        for link in proposals(data, docs.values()):
            edge = (link["source"], link["relation"], link["target"])
            if edge[1] == "VARIANT_OF" and edge[::-1] in saved | proposed:
                continue
            proposed.add(edge)
    return saved, proposed - saved


def change_link(actor, link: Link, revisions: dict, *, add: bool):
    """Apply an explicit manager decision and audit it in one transaction."""
    admin(actor)
    if link.source == link.target:
        raise ValueError("Choose two different files.")
    args = (link.source, link.relation, link.target)
    with connect(True) as con:
        for key in (link.source, link.target):
            row = con.execute(
                "SELECT revision FROM assets WHERE id=? AND status='approved'", (key,)
            ).fetchone()
            if not row or row[0] != revisions.get(key):
                raise ValueError("A publication changed. Reload the catalog.")
        sql = (
            "INSERT OR IGNORE INTO links(source,relation,target) VALUES(?,?,?)"
            if add
            else "DELETE FROM links WHERE source=? AND relation=? AND target=?"
        )
        if con.execute(sql, args).rowcount != 1:
            raise ValueError("The connection has changed. Reload the catalog.")
        con.execute(
            "INSERT INTO edits(asset,revision,actor,changes,action) VALUES(?,?,?,?,?)",
            (
                link.source,
                revisions[link.source],
                actor,
                link.model_dump_json(),
                "link" if add else "unlink",
            ),
        )
