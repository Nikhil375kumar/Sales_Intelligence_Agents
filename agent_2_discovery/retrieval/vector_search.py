import numpy as np

from config import EMBED
from shared.embeddings import infer


def similarity(db, query: str, ids: set):
    if not ids:
        return {}
    q = infer([query])[0]
    scores = {}
    keys = sorted(ids)
    for offset in range(0, len(keys), 128):
        batch = keys[offset : offset + 128]
        marks = ",".join("?" for _ in batch)
        rows = db.execute(
            f"SELECT asset,model,data FROM vectors WHERE asset IN ({marks}) ORDER BY asset",
            batch,
        )
        for key, model, data in rows:
            if model != EMBED:
                raise ValueError("Embedding incompatible. Re-index required.")
            scores[key] = float(
                np.max(np.frombuffer(data, dtype=np.float32).reshape(-1, len(q)) @ q)
            )
    if len(scores) != len(keys):
        raise ValueError("Embedding missing. Re-index required.")
    return scores
