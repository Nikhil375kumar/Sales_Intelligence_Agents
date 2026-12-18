import hashlib
import re


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.casefold()))


def compact(text: str) -> str:
    return " ".join(text.split())
