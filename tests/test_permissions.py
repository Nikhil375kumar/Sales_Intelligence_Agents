import pytest

from shared.permissions import admin, users, visible


def test_unknown_identity():
    from shared.permissions import groups

    with pytest.raises(PermissionError):
        groups("nonexistent-user")


def test_access():
    assert visible({"access_level": "public"}, set())
    assert not visible({}, {"content-admins"})
    assert not visible({"access_level": "internal"}, set())
    restricted = {"access_level": "client_confidential", "allowed_groups": ["team"]}
    assert not visible(restricted, {"all-employees"})
    assert visible(restricted, {"team"})
    assert visible(restricted, {"content-admins"})


def test_non_manager():
    with pytest.raises(PermissionError):
        admin(
            next(k for k, v in users().items() if "content-admins" not in v["groups"])
        )
