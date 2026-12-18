from config import TOP


def diverse(keys: list, items: dict, edges: list) -> list:
    """Penalize repeated purposes and collapse connected editions."""
    families = {k: {k} for k in items}
    older = set()
    for s, r, t in edges:
        if r in {"DUPLICATE_OF", "VARIANT_OF", "SUPERSEDES"}:
            group = families[s] | families[t]
            for k in group:
                families[k] = group
            older.add(t if r == "SUPERSEDES" else s)
    chosen = []
    seen = set()
    left = list(keys)
    while left and len(chosen) < TOP:

        def penalty(k):
            c = items[k]["common"]
            purpose = items[k]["business_context"]["asset_purpose"]
            return (
                keys.index(k)
                + 2 * (c["asset_type"] in seen)
                + 2 * (purpose in seen)
                + 5 * (k in older)
                + 15 * (c["status"] == "superseded")
            )

        k = min(left, key=penalty)
        chosen.append(k)
        seen.update(
            [
                items[k]["common"]["asset_type"],
                items[k]["business_context"]["asset_purpose"],
            ]
        )

        left = [j for j in left if j not in families[k]]
    return chosen
