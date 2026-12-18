"""Verify configuration loading without contacting Groq or using real credentials."""

import os
import shutil
import subprocess
import sys

import pytest

import config
import main


@pytest.mark.parametrize("override", [False, True])
def test_project_env_from_another_directory(tmp_path, override):
    project = tmp_path / "project"
    project.mkdir()
    shutil.copy(config.__file__, project / "config.py")
    (project / ".env").write_text("GROQ_API_KEY=fixture-key\n", encoding="utf-8-sig")
    (tmp_path / ".env").write_text("GROQ_API_KEY=wrong-directory\n")
    env = os.environ.copy()
    env.pop("GROQ_API_KEY", None)
    if override:
        env["GROQ_API_KEY"] = "explicit-key"
    expected = "explicit-key" if override else "fixture-key"
    subprocess.run(
        [
            sys.executable,
            "-c",
            f"from project.config import groq_api_key; assert groq_api_key() == '{expected}'",
        ],
        cwd=tmp_path,
        env=env,
        check=True,
    )


def test_launcher_reports_missing_key_without_prompt(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="GROQ_API_KEY"):
        main.launch()
