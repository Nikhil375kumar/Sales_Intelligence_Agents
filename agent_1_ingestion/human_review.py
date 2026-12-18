import json
from copy import deepcopy

from shared.models import Decision
from shared.permissions import users


def editable(draft: dict) -> dict:
    return {
        "action": "approve",
        **{
            k: deepcopy(draft[k])
            for k in ("common", "business_context", "asset_specific", "links")
        },
    }


def validate(draft: dict, decision: Decision) -> dict:
    data = draft | decision.model_dump(exclude={"action"})
    if decision.action == "reject":
        return data
    c = data["common"]
    for block in ("common", "business_context", "asset_specific"):
        if data[block].keys() != draft[block].keys():
            raise ValueError(f"Keep the {block} schema intact")
    for key in ("asset_id", "asset_type", "file_name", "location"):
        if c[key] != draft["common"][key]:
            raise ValueError(f"{key} is immutable")
    for k, v in data["asset_specific"].items():
        if type(v) is not type(draft["asset_specific"][k]):
            raise ValueError(f"Unexpected type for {k}")
    if not all(isinstance(v, str) for k, v in c.items() if k != "allowed_groups"):
        raise ValueError("Common values must be strings")
    if not c["title"].strip():
        raise ValueError("A reviewed title is required")
    if c["status"] not in {"current", "superseded"}:
        raise ValueError("Invalid lifecycle")
    if c["access_level"] not in {"public", "internal", "client_confidential"}:
        raise ValueError("Explicit access decision required")
    allowed = c["allowed_groups"]
    known = {g for user in users().values() for g in user["groups"].split(";")}
    if not isinstance(allowed, list) or any(g not in known for g in allowed):
        raise ValueError("Unknown access group")
    if c["access_level"] != "client_confidential" and allowed:
        raise ValueError("Groups require confidential access")
    for link in decision.links:
        if (
            c["asset_id"] not in {link.source, link.target}
            or link.source == link.target
        ):
            raise ValueError("Invalid link endpoints")
    return data


def changes(before: dict, after: dict) -> str:
    diff = {}
    for block in ("common", "business_context", "asset_specific"):
        for k, v in after[block].items():
            old = before[block].get(k)
            if old != v:
                diff[f"{block}.{k}"] = [old, v]
    if before["links"] != after["links"]:
        diff["links"] = [before["links"], after["links"]]
    return json.dumps(diff)
