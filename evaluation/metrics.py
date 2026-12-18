"""Graded retrieval metrics. None denotes an undefined denominator."""

from math import log2
from statistics import mean


def average(values):
    valid = [v for v in values if v is not None]
    return mean(valid) if valid else None


def ratio(n, d):
    return n / d if d else None


def dcg(grades):
    return sum((2**grade - 1) / log2(i + 2) for i, grade in enumerate(grades[:5]))


def score(ids, labels):
    expected = {r["asset_id"]: r["grade"] for r in labels if r["grade"] > 0}
    return {
        "recall5": ratio(len(set(ids[:5]) & expected.keys()), len(expected)),
        "ndcg5": ratio(
            dcg([expected.get(k, 0) for k in ids]),
            dcg(sorted(expected.values(), reverse=True)),
        ),
    }
