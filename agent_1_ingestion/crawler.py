"""Read only the configured corpus. One direct child of repos is one asset."""

import re
from pathlib import Path

from config import CORPUS, REPOS
from shared.utils import compact, digest

from .extractors import code_extractor, pdf_extractor, pptx_extractor


def paths(source: str = "") -> list[Path]:
    base = CORPUS.resolve(strict=True)
    folder = (base / source).resolve(strict=True)
    if not folder.is_relative_to(base):
        raise ValueError("Select a source inside corpus")
    files = [
        p
        for p in (base / "drives").rglob("*")
        if p.suffix.lower() in {".pptx", ".pdf"}
        and p.is_file()
        and not p.name.startswith("~$")
    ]
    files.extend(p for p in (base / "repos").iterdir() if p.is_dir())
    return sorted(
        p
        for p in files
        if p.resolve().is_relative_to(base) and p.is_relative_to(folder)
    )


def fingerprint(path: Path) -> str:
    if path.is_file():
        return digest(path.read_bytes())
    return digest(
        "".join(
            f"{p.relative_to(path)}:{digest(p.read_bytes())}\n"
            for p in code_extractor.sources(path)
        ).encode()
    )


def read(path: Path) -> dict:
    rel = path.relative_to(CORPUS.resolve())
    kind = (
        "repo"
        if path.is_dir()
        else {".pptx": "deck", ".pdf": "pdf"}[path.suffix.lower()]
    )
    module = {"repo": code_extractor, "deck": pptx_extractor, "pdf": pdf_extractor}[
        kind
    ]
    items, facts, props = module.extract(path)
    evidence = {k: compact(v) for k, v in items.items() if compact(v)}
    if not evidence:
        raise ValueError(f"No readable content in {path.name}")
    location = REPOS + "/" + path.name if kind == "repo" else rel.as_posix()
    common = dict(
        asset_id=digest(location.encode())[:24],
        location=location,
        file_name=path.name,
        asset_type=kind,
        region=rel.parts[1] if kind != "repo" else "",
        **props,
    )
    numbers = set(
        re.findall(r"\bER-\d+\b", (" ".join([str(rel), *evidence.values()])).upper())
    )
    common["er_number"] = next(iter(numbers)) if len(numbers) == 1 else ""
    return {"common": common, "asset_specific": facts, "evidence": evidence}


def select(source: str = ""):
    er = source.upper() if re.fullmatch(r"ER-\d+", source, re.IGNORECASE) else ""
    if source == "corpus":
        source = ""
    source = source.removeprefix("corpus/")
    if source.startswith(REPOS + "/"):
        source = "repos/" + source[len(REPOS) + 1 :]
    for path in paths("" if er else source):
        if not er or er == read(path)["common"]["er_number"]:
            yield path
