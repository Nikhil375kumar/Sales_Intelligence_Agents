"""Read-only retrieval over permitted records. Gaps have a separate write."""

import json

from config import CROSS_FLOOR, MIN_SCORE, TOP
from database.db_manager import connect
from shared.logger import step, traced
from shared.permissions import groups, visible
from shared.utils import digest, words

from .asset_cards import card
from .hybrid_search import retrieve
from .query_understanding import FORMATS, understand
from .reranker import score_pairs
from .result_processor import diverse
from .retrieval.keyword_search import search_terms
from .retrieval.metadata_search import matches

METHODS = ("keyword", "vector", "hybrid", "cross", "full", "diverse")


_FORMAT_WORDS = set().union(
    *FORMATS.values(), {"case", "study", "studies", "material", "assets"}
)


def partial_matches(order: list, items: dict, query: str, sim: dict) -> list:
    """Require a near miss and two distinct topic terms in one source excerpt."""
    topic = search_terms(query) - _FORMAT_WORDS
    if len(topic) < 2:
        return []
    matches = []
    for key in order:
        if sim.get(key, 0) < MIN_SCORE * 0.8:
            continue
        if any(
            len(topic & words(text)) >= 2 for text in items[key]["evidence"].values()
        ):
            matches.append(key)
            if len(matches) == min(TOP, 2):
                break
    return matches


def supported(item: dict, query: str, score: float) -> bool:
    """For a negative relevance logit require corroboration across the source."""
    if score < CROSS_FLOOR:
        return False
    terms = search_terms(query) - _FORMAT_WORDS
    if score >= 0 or len(terms) < 2:
        return True
    # Two independent topic terms may be supported on separate pages.
    context = item.get("business_context", {})
    labels = " ".join(
        context.get(k, "") for k in ("industry", "solution_area", "persona")
    )
    found = terms & words(labels)
    for text in item["evidence"].values():
        found.update(terms & words(text))
        if len(found) >= 2:
            return True
    return False


@traced("local discovery")
def search(
    actor: str,
    query: str,
    method="full",
    *,
    intent=None,
    log_gap: bool = True,
    audit: dict | None = None,
) -> dict:
    if method not in METHODS:
        raise ValueError("Unknown experiment")
    member = groups(actor)
    intent = intent or understand(query)
    with connect() as db:
        db.execute("BEGIN")
        with step("authorize", "reference groups"):
            permitted = {}
            for k, body in db.execute(
                "SELECT id,published FROM assets WHERE status='approved' ORDER BY id"
            ):
                data = json.loads(body)
                if visible(data["common"], member):
                    permitted[k] = data
            edges = [
                tuple(row)
                for row in db.execute("SELECT * FROM links")
                if row[0] in permitted and row[2] in permitted
            ]
            items = {k: v for k, v in permitted.items() if matches(v, intent)}
        if audit is not None:
            audit.update(permitted=set(permitted), filtered=set(items))
        order, sim, reasons = retrieve(db, items, intent, query, method)
    if method in {"full", "diverse"}:
        with step("lineage", "reviewed edges"):
            leading = set(order[:3])
            neighbors = {
                k
                for s, r, t in edges
                if s in leading or t in leading
                for k in (s, t)
                if k in items and k not in leading
            }
            for k in neighbors:
                reasons[k].append("reviewed link to a leading result")
            position = {k: i for i, k in enumerate(order)}
            order.sort(key=lambda k: position[k] - 2 * (k in neighbors))
    if method in {"cross", "full"}:
        candidates = order[: max(10, TOP * 2)]
        if audit is not None:
            audit["candidates"] = set(candidates)
        pairs = score_pairs(candidates, items, query)
        order = sorted(pairs, key=pairs.get, reverse=True)
        if method == "full":
            order = [
                k
                for k in order
                if "engagement" in reasons[k] or supported(items[k], query, pairs[k])
            ]
    with step("select and explain", "diversity + lineage"):
        relevant = [
            k
            for k in order
            if method == "keyword"
            or (method == "full" and pairs[k] > 0)
            or sim[k] >= MIN_SCORE
            or "engagement" in reasons[k]
        ]
        if audit is not None:
            audit["relevant"] = set(relevant)
        if method in {"full", "diverse"}:
            relevant = diverse(relevant, permitted, edges)
        chosen = relevant[:TOP] or partial_matches(order, items, query, sim)
        cards = [card(k, permitted, edges, reasons, query, sim) for k in chosen]
    if not relevant and log_gap:
        with connect(True) as db:
            db.execute(
                "INSERT INTO gaps(actor,request) VALUES(?,?)",
                (actor, digest(query.encode())),
            )
    return {
        "filters": intent.model_dump(),
        "method": method,
        "results": cards if relevant else [],
        "partial": [] if relevant else cards,
        "no_match": not relevant,
    }
