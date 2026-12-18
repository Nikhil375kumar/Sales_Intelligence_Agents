"""Resolve the supplied data in place. No files are copied or created."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
# Resolve from the project root regardless of the terminal working directory.
load_dotenv(ROOT / ".env", override=False, encoding="utf-8-sig", interpolate=False)


def groq_api_key() -> str:
    """Validate credentials at the application boundary, never during test imports."""
    key = os.getenv("GROQ_API_KEY", "").strip()
    if (
        not key
        or not key.isprintable()
        or not key.isascii()
        or any(c.isspace() for c in key)
    ):
        raise ValueError(
            "Set GROQ_API_KEY in Sales_Intelligence_Agents/.env and restart python main.py."
        )
    return key


DEFAULT_PACK = (
    ROOT.parent
    / "Technical Assignment - Sales Intelligence Agents"
    / "SIA_Starter_Pack"
    / "SIA_Starter_Pack"
)
PACK = Path(os.getenv("SIA_PACK_DIR") or DEFAULT_PACK).expanduser()
if os.name == "nt" and not str(PACK).startswith("\\\\"):
    PACK = Path("\\\\?\\" + str(PACK))
CORPUS = PACK / "corpus"
REFERENCE = PACK / "reference"
HOME = Path(
    os.getenv("SIA_HOME") or Path(os.getenv("LOCALAPPDATA", Path.home())) / "SIA"
)
DB = Path(os.getenv("SIA_DB") or HOME / "catalog.db")
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
EMBED = "all-MiniLM-L6-v2"
CROSS = "ms-marco-MiniLM-L6-v2"
REPOS = os.getenv("SIA_REPOS", "https://github.example.com/accelerators").rstrip("/")
TOP = int(os.getenv("SIA_TOP", "5"))
MIN_SCORE = float(os.getenv("SIA_MIN_SCORE", "0.35"))

CROSS_FLOOR = float(os.getenv("SIA_CROSS_FLOOR", "-8"))
