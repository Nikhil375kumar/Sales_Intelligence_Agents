from config import CROSS
from shared.embeddings import infer
from shared.logger import step

from .retrieval.keyword_search import search_terms


def passage(item: dict, query: str) -> str:
    """Put relevant evidence before long fields that would exhaust the token window."""
    terms = search_terms(query)
    context = item["business_context"]
    header = " ".join(
        [
            item["common"]["title"],
            context["asset_purpose"],
            context["industry"],
            context["solution_area"],
            context["persona"],
        ]
    )
    windows = (
        text[i : i + 600]
        for text in item["evidence"].values()
        for i in range(0, len(text), 480)
    )
    ranked = sorted(windows, key=lambda text: -len(terms & search_terms(text)))
    return " ".join([header[:400], *ranked[:2], context.get("business_problem", "")])


def score_pairs(keys: list, items: dict, query: str) -> dict[str, float]:
    if not keys:
        return {}
    with step("rerank", CROSS):
        scores = infer([(query, passage(items[k], query)) for k in keys], CROSS)
    return dict(zip(keys, map(float, scores), strict=True))
