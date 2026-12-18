import time

from agent_2_discovery.query_understanding import understand
from agent_2_discovery.workflow import search

from .discovery_evaluation import evaluate, summarize


def compare(gold, questions, mapping, methods):
    runs = {m: [] for m in methods}
    for q in questions:
        start = time.perf_counter()
        try:
            intent = understand(q["query"])
        except (ValueError, OSError, RuntimeError, KeyError) as exc:
            for rows in runs.values():
                rows.append({"query_id": q["query_id"], "error": str(exc)})
            if isinstance(exc, RuntimeError):
                break
            continue
        parse = time.perf_counter() - start
        for m in methods:
            start = time.perf_counter()
            row = {"query_id": q["query_id"]}
            try:
                audit = {}
                output = search(
                    q["user_id"],
                    q["query"],
                    m,
                    intent=intent,
                    log_gap=False,
                    audit=audit,
                )
                row["seconds"] = time.perf_counter() - start + parse
                row.update(evaluate(gold, q, output, mapping, audit))
            except Exception as exc:  # noqa: BLE001 - preserve failures from optional ONNX kernels
                row["error"] = str(exc)
            runs[m].append(row)
    return {
        m: {"summary": summarize(rows), "queries": rows, "scheduled": len(questions)}
        for m, rows in runs.items()
    }
