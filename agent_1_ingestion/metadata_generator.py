from config import MODEL
from shared.llm import ask
from shared.logger import traced

from .evidence import outcome_section, support
from .prompts import SYSTEM
from .schemas import Draft, Extraction

DRAFT_VERSION = 4
EXCERPT_BUDGET = 4300


def unique_labels(value: str) -> str:
    """Keep source order and spelling while removing repeated labels."""
    labels = {}
    for part in value.replace(";", ",").split(","):
        label = " ".join(part.split())
        if label:
            labels.setdefault(label.casefold(), label)
    return ", ".join(labels.values())


def excerpts(record: dict) -> dict[str, str]:
    """Reserve space for documentation and reuse space left by short slides."""

    def priority(label: str) -> int:
        name = label.casefold()
        if "readme" in name:
            return 0
        if name.endswith((".md", ".rst", ".txt")):
            return 1
        return 2

    items = record["evidence"]
    order = sorted(items, key=priority)[:48]
    if not order:
        raise ValueError("Cannot draft metadata without source evidence.")
    remaining = EXCERPT_BUDGET
    sizes = {}
    weights = {k: (4, 2, 1)[priority(k)] for k in order}
    total = sum(weights.values())
    for key in sorted(order, key=lambda k: len(items[k]) / weights[k]):
        size = min(len(items[key]), remaining * weights[key] // total)
        sizes[key] = size
        remaining -= size
        total -= weights[key]
    return {k: items[k][: sizes[k]] for k in order}


INSTRUCTIONS = {
    "pdf": "Use section headings to distinguish case studies from solution briefs. Keep publication dates separate from versions.",
    "deck": "Check slide titles and speaker notes for audience and purpose. Distinguish pilot results from forecasts.",
    "repo": "Classify reusable implementation projects as code accelerators when supported. Use README and dependency manifests. Distinguish APIs the code calls from endpoints it exposes. Only claim deployment methods shown in files.",
}


@traced("Groq + evidence coverage")
def generate(record: dict, model: str = MODEL) -> dict:
    refs = excerpts(record)
    text = "\n".join(f"{i}. {k}: {v}" for i, (k, v) in enumerate(refs.items(), 1))
    origin = record["common"]
    folders = str(origin.get("location", "")).replace(chr(92), "/").split("/")[:-1]
    context = " / ".join(folders[2:8]) if folders[:1] == ["drives"] else ""
    raw = ask(
        SYSTEM + "\n" + INSTRUCTIONS[origin["asset_type"]],
        f"Folder labels: {context}\n"
        f"Source type: {origin['asset_type']}. File: {origin['file_name']}\n" + text,
        Extraction,
        model,
        retry_fields=True,
    )
    data = Draft(**record, business_context={}, signals={}, links=[]).model_dump()
    common = data["common"]
    common.update(access_level="", allowed_groups=[], status="current")
    for block in ("common", "asset_specific"):
        for key, value in data[block].items():
            observed = value not in ("", None) and key not in {
                "status",
                "allowed_groups",
            }
            data["signals"][key] = {
                "confidence": 1.0 if observed else None,
                "source": "direct parser observation"
                if observed
                else "review required",
            }
    data["draft_version"] = DRAFT_VERSION
    data["extraction_model"] = model
    evidence = data["evidence"]
    results, locations = outcome_section(evidence)
    for key, value in raw.model_dump().items():
        if (
            key == "language"
            and origin["asset_type"] == "repo"
            and data["asset_specific"].get("languages")
        ):
            common[key] = ", ".join(data["asset_specific"]["languages"])
            data["signals"][key] = {
                "confidence": 1.0,
                "source": "Source file extensions",
            }
            continue
        val = value.strip()
        if val.casefold() in {"none", "null", "n/a", "not applicable"}:
            val = ""
        if key in {"industry", "persona", "solution_area"}:
            val = unique_labels(val)
        sources = evidence
        if key in {"title", "version"}:
            sources = {**evidence, "File name": origin["file_name"]}
        if key == "outcomes" and results:
            # Retain the original text even if the model drops a qualifier.
            val = results
            sources = {label: evidence[label] for label in locations}
        signal = support(val, sources)
        if key == "outcomes" and results:
            signal.update(
                source=", ".join(locations),
                locations=locations,
                confidence=1.0,
                method="verbatim source section",
            )
        warning = (
            key == "asset_purpose"
            and common["asset_type"] != "repo"
            and "code accelerator" in val.lower()
        )
        data["signals"][key] = {**signal, "conflict": warning}
        block = (
            "common"
            if key in {"title", "language"}
            else "asset_specific"
            if key in {"frameworks", "apis", "databases", "deployability", "version"}
            else "business_context"
        )
        data[block][key] = val
    return data
