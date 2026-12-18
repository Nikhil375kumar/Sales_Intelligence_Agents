"""Keep test telemetry separate from application measurements."""

import pytest

from shared import logger


@pytest.fixture(autouse=True)
def isolate_traces(monkeypatch, tmp_path):
    monkeypatch.setattr(logger, "DB", tmp_path / "events.db")
