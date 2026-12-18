from config import EMBED
from shared.logger import step

from .retrieval.keyword_search import keyword
from .retrieval.metadata_search import facets
from .retrieval.vector_search import similarity


def retrieve(
    db, items: dict, intent, query: str, method: str
) -> tuple[list, dict, dict]:
    ids = set(items)
    with step("metadata", "SQLite + facets"):
        reasons = {k: facets(v, intent, query) for k, v in items.items()}
        meta = sorted((k for k in items if reasons[k]), key=lambda k: -len(reasons[k]))
    with step("keywords", "FTS5"):
        bm = keyword(db, query, ids) if method != "vector" else []
    with step("semantic", EMBED):
        sim = (
            similarity(db, query + " " + intent.topic, ids)
            if method != "keyword"
            else {}
        )
        vector = sorted(sim, key=sim.get, reverse=True)
    with step("rank fusion", "RRF"):
        ranks = [bm, vector]
        if method not in {"keyword", "vector"}:
            ranks.append(meta)
        scores = {}
        for ranking in ranks:
            for i, key in enumerate(ranking, 1):
                scores[key] = scores.get(key, 0) + 1 / (60 + i)
        order = sorted(scores, key=scores.get, reverse=True)
    return order, sim, reasons
