from shared.utils import words

from .retrieval.keyword_search import search_terms


def best_excerpt(evidence: dict[str, str], terms: set[str]) -> tuple[str, str]:
    """Score only visible text. Prefer readable documentation for code projects."""

    def passages():
        for label, source in evidence.items():
            doc = label.lower().endswith((".md", ".rst", ".txt"))
            for start in range(0, max(1, len(source)), 150):
                text = source[start : start + 300]
                hits = len(terms & words(text))
                score = (bool(hits), hits + 2 * doc, doc)
                yield score, label, text
                if start + 300 >= len(source):
                    break

    _, label, text = max(passages(), key=lambda passage: passage[0])
    return label, text


def card(
    key: str, items: dict, edges: list, reasons: dict, query: str, sim: dict
) -> dict:
    d = items[key]
    c = d["common"]
    related = []
    for s, r, t in edges:
        if key in (s, t):
            other = t if s == key else s
            related.append(
                {
                    "id": other,
                    "title": items[other]["common"]["title"],
                    "relation": r,
                    "outgoing": s == key,
                }
            )
    terms = search_terms(query)
    locator, text = best_excerpt(d["evidence"], terms)
    context = d["business_context"]
    matched = sorted(terms & words(text))
    explanation = reasons[key].copy()
    if matched:
        explanation.append("excerpt terms: " + ", ".join(matched[:6]))
    if key in sim:
        explanation.append(f"cosine {sim[key]:.3f}")
    return {
        "id": key,
        "title": c["title"],
        "kind": c["asset_type"],
        "purpose": context["asset_purpose"],
        "problem": context.get("business_problem", ""),
        "solution": context.get("solution_area", ""),
        "audience": context.get("persona", ""),
        "access": c["access_level"],
        "region": c["region"],
        "status": c["status"],
        "location": c["location"],
        "why": explanation,
        "similarity": sim.get(key),
        "evidence": f"{locator} · {text}",
        "related": related,
    }
