"""Trusted mock identities are loaded on each operation."""

import csv

from config import REFERENCE


def users() -> dict[str, dict]:
    with (REFERENCE / "users.csv").open(encoding="utf-8-sig") as f:
        return {u["user_id"]: u for u in csv.DictReader(f)}


def groups(user: str) -> set[str]:
    if user not in (directory := users()):
        raise PermissionError("Unknown identity")
    return set(directory[user]["groups"].split(";"))


def admin(user: str) -> None:
    if "content-admins" not in groups(user):
        raise PermissionError("Content manager access required")


def visible(common: dict, member: set[str]) -> bool:
    access = common.get("access_level")
    if access == "public":
        return True
    if access == "internal":
        return "all-employees" in member
    return access == "client_confidential" and bool(
        member.intersection({"content-admins", *common.get("allowed_groups", [])})
    )
