import ast
import re
from pathlib import Path

LANG = {
    ".py": "Python",
    ".jsx": "JSX",
    ".js": "JavaScript",
    ".dart": "Dart",
    ".ts": "TypeScript",
    ".tsx": "TSX",
    ".java": "Java",
    ".go": "Go",
}


def sources(path: Path):
    for p in sorted(path.rglob("*")):
        if (
            not p.is_file()
            or not p.resolve().is_relative_to(path)
            or any(
                s.startswith(".")
                or s in {"node_modules", "vendor", "build", "dist", "__pycache__"}
                for s in p.relative_to(path).parts
            )
        ):
            continue
        if (
            p.suffix in LANG
            or p.suffix in {".md", ".toml", ".yaml", ".yml"}
            or p.name in {"requirements.txt", "package.json", "Dockerfile"}
        ):
            yield p


def extract(path: Path) -> tuple[dict, dict, dict]:
    items = {}
    languages = set()
    imports = set()
    for p in sources(path):
        text = p.read_text(encoding="utf-8", errors="replace")[:50000]
        if p.suffix in LANG:
            languages.add(LANG[p.suffix])
        if p.suffix == ".py":
            for node in ast.walk(
                ast.parse(p.read_text(encoding="utf-8-sig", errors="replace"))
            ):
                if isinstance(node, ast.Import):
                    imports.update(a.name.split(".")[0] for a in node.names)
                if isinstance(node, ast.ImportFrom) and node.module:
                    imports.add(node.module.split(".")[0])
        items[p.relative_to(path).as_posix()] = re.sub(
            r"(?im)^.*(?:api_key|password|secret|token)\s*[:=].*$", "[redacted]", text
        )[:3500]
    return (
        items,
        {
            "languages": sorted(languages),
            "imports": sorted(imports),
            "files": len(items),
        },
        {},
    )
