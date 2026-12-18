import re

from shared.utils import words

from .keyword_search import search_terms


def matches(data, intent):
    c = data["common"]
    b = data["business_context"]
    if intent.required_type and c["asset_type"] != intent.required_type:
        return False
    required = words(intent.required_purpose)
    return all(
        any(x.startswith(w[:4]) for x in words(b["asset_purpose"])) for w in required
    )


def facets(data, intent, query):
    c = data["common"]
    b = data["business_context"]
    reasons = []
    if c["er_number"] and c["er_number"].upper() in re.findall(
        r"\bER-\d+\b", query.upper()
    ):
        reasons.append("engagement")
    for key in ("industry", "persona", "solution_area", "region"):
        if (
            search_terms(getattr(intent, key))
            & search_terms((c if key == "region" else b)[key])
            & search_terms(query)
        ):
            reasons.append(key.replace("_", " "))
    return reasons
