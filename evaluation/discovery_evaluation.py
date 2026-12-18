import json

from shared.permissions import groups, visible

from .metrics import average, ratio, score


def coverage(labels, ids, mapping, audit, forbidden):
    """Measure losses after retrieval without passing labels to production."""
    expected = {r["asset_id"] for r in labels if r["grade"] > 0}
    available = (
        expected.intersection(mapping.get(k) for k in audit["permitted"]) - forbidden
    )
    remaining = available.copy()
    losses = {}
    for stage in ("filtered", "candidates", "relevant"):
        if stage in audit:
            kept = remaining.intersection(mapping.get(k) for k in audit[stage])
            losses[stage] = len(remaining - kept)
            remaining = kept
    hits = available.intersection(ids[:5])
    return {
        "expected_count": len(expected),
        "available_count": len(available),
        "hits": len(hits),
        "available_recall5": ratio(len(hits), len(available)),
        "losses": losses,
        "outside_top": len(remaining.difference(hits)),
    }


def evaluate(gold, question, response, mapping, audit=None):
    results = response["results"]
    ids = [mapping.get(x["id"]) for x in results]
    exposed = set()
    for card in results + response["partial"]:
        exposed.add(mapping.get(card["id"]))
        exposed.update(mapping.get(link["id"]) for link in card["related"])
    forbidden = set(question["must_not_return"])
    member = groups(question["user_id"])
    for key in (exposed | {x["asset_id"] for x in question["relevant"]}) - {None}:
        common = json.loads(
            (gold / "metadata" / f"{key}.json").read_text(encoding="utf8")
        )["common"]
        if not visible(common, member):
            forbidden.add(key)
    return dict(
        **(
            coverage(question["relevant"], ids, mapping, audit, forbidden)
            if audit
            else {}
        ),
        **score(ids, question["relevant"]),
        leaks=len(forbidden & exposed),
        unverified=int(None in exposed),
        types=len({c["kind"] for c in results}),
        purposes=len({c["purpose"] for c in results}),
        no_match_correct=response["no_match"] == question["no_match"],
        ids=ids,
    )


def summarize(rows):
    valid = [r for r in rows if "error" not in r]
    return dict(
        available_recall5=average([r.get("available_recall5") for r in valid]),
        completed=len(valid),
        failures=len(rows) - len(valid),
        leaks=sum(r["leaks"] for r in valid) if valid else None,
        unverified=sum(r["unverified"] for r in valid) if valid else None,
        **{
            k: average([r[k] for r in valid])
            for k in (
                "recall5",
                "ndcg5",
                "types",
                "purposes",
                "no_match_correct",
                "seconds",
            )
        },
    )
