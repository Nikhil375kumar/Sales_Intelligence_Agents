import csv
import json
from pathlib import Path

from database.db_manager import connect
from shared.utils import words

from .metrics import average, ratio

FIELDS = ("industry", "persona", "asset_purpose", "solution_area")


def ids(gold):
    with (gold / "manifest.csv").open(encoding="utf-8-sig") as f:
        manifest = {
            Path(r["local_path"]).relative_to("corpus").as_posix(): r["asset_id"]
            for r in csv.DictReader(f)
        }
    with connect() as db:
        mapping = {
            k: manifest.get(Path(path).as_posix())
            for k, path in db.execute("SELECT id,path FROM assets")
        }
    return manifest, mapping


def normalized(value):
    return words(" ".join(value) if isinstance(value, list) else str(value or ""))


def evaluate(gold, mapping):
    hits = {k: [] for k in FIELDS}
    overlap = {k: [] for k in FIELDS}
    edits = []
    approved = 0
    with connect() as db:
        for row in db.execute("SELECT * FROM assets"):
            ref = mapping.get(row["id"])
            if not ref:
                continue
            truth = json.loads(
                (gold / "metadata" / f"{ref}.json").read_text(encoding="utf8")
            )["business_context"]
            draft = json.loads(row["draft"])["business_context"]
            for field in FIELDS:
                expected_words = normalized(truth[field])
                predicted_words = normalized(draft[field])
                hits[field].append(expected_words == predicted_words)
                overlap[field].append(
                    ratio(
                        2 * len(expected_words & predicted_words),
                        len(expected_words) + len(predicted_words),
                    )
                )
            if row["status"] == "approved":
                approved += 1
                final = json.loads(row["published"])["business_context"]
                edits.extend(final[k] != draft[k] for k in FIELDS)
        links = {
            (mapping[s], r, mapping[t])
            for s, r, t in db.execute(
                "SELECT source,relation,target FROM links JOIN assets a ON source=a.id JOIN assets b ON target=b.id WHERE a.status='approved' AND b.status='approved'"
            )
        }
    with (gold / "relationships.csv").open(encoding="utf-8-sig") as f:
        expected = {
            (r["source"], r["relationship"], r["target"]) for r in csv.DictReader(f)
        }
    return {
        "drafts": len(hits[FIELDS[0]]),
        "approved": approved,
        "accuracy": {k: average(v) for k, v in hits.items()},
        "word_f1": {k: average(v) for k, v in overlap.items()},
        "edit_rate": average(edits),
        "lineage_precision": ratio(len(expected & links), len(links)),
        "lineage_recall": ratio(len(expected & links), len(expected))
        if approved
        else None,
    }
