"""Locate literal evidence independently of the model's formatting."""

import re

from shared.utils import compact, words


def _phrase(value: str) -> str:
    return " ".join(re.findall(r"\w+|[%€$£+#]", value.casefold()))


def support(value: str, evidence: dict[str, str]) -> dict:
    """Count only complete phrases or list entries found in a source."""
    tokens = words(value)
    covered: set[str] = set()
    locations = []
    parts = [value, *re.split(r"[,;•]\s*", value)]
    normalized = {key: f" {_phrase(text)} " for key, text in evidence.items()}
    for part in parts:
        phrase = _phrase(part)
        if not phrase or not words(part) - covered:
            continue
        for key, text in normalized.items():
            if f" {phrase} " in text:
                covered.update(words(part))
                if key not in locations:
                    locations.append(key)
                break
    return {
        "confidence": round(len(covered) / len(tokens), 3) if covered else None,
        "source": ", ".join(locations) or ("no matching quote" if tokens else "no value"),
        "locations": locations,
    }


def outcome_section(evidence: dict[str, str]) -> tuple[str, list[str]]:
    """Preserve complete labeled result blocks, including across PDF page breaks."""
    quotes, locations = [], []
    in_results = False
    for label, text in evidence.items():
        if label.startswith("Slide "):
            match = re.match(r"^(?:results|outcomes|business impact)\s*[:•–-]?\s+", text, re.I)
            if match:
                quotes.append(text[match.end():].strip())
                locations.append(label)
            continue
        if not label.startswith("Page "):
            continue
        heading = re.search(r"\b(?:results\s+outcomes?|business outcomes|results:|outcomes:)\s*", text, re.I)
        if heading:
            in_results = True
            text = text[heading.end():]
        elif in_results:
            text = re.sub(r"^.{0,140}?\bPage\s+\d+\s+", "", text, count=1, flags=re.I)
        else:
            continue
        end = re.search(r"\b(?:technologies|technology stack|next steps|references|appendix)\b", text, re.I)
        quote = compact(text[:end.start()] if end else text).strip(" •:")
        if quote:
            quotes.append(quote)
            locations.append(label)
        in_results = end is None
    return " ".join(quotes), locations
