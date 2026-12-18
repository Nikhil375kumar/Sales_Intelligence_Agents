from shared.utils import words

# Keep the original question intact for embedding and intent inference.
_STOP = frozenset(
    [
        "a",
        "about",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "for",
        "from",
        "give",
        "has",
        "have",
        "how",
        "i",
        "in",
        "into",
        "is",
        "it",
        "its",
        "me",
        "my",
        "of",
        "on",
        "or",
        "our",
        "please",
        "show",
        "some",
        "that",
        "the",
        "their",
        "there",
        "these",
        "this",
        "to",
        "us",
        "was",
        "we",
        "what",
        "when",
        "where",
        "which",
        "who",
        "will",
        "with",
        "would",
        "you",
        "your",
        "find",
        "need",
        "looking",
    ]
)


def search_terms(text: str) -> set[str]:
    return words(text) - _STOP


def keyword(db, query: str, ids: set) -> list:
    tokens = search_terms(query)
    if not tokens or not ids:
        return []
    expr = " OR ".join(f'"{w}"' for w in sorted(tokens))
    marks = ",".join("?" for _ in ids)
    return [
        row[0]
        for row in db.execute(
            f"SELECT asset FROM terms WHERE terms MATCH ? AND asset IN ({marks}) ORDER BY bm25(terms),asset",
            (expr, *ids),
        )
    ]
