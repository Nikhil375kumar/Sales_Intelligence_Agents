"""Run identical Groq prompts with explicit model choices."""

import argparse
import json
import time

import psutil

from agent_1_ingestion.crawler import read, select
from agent_1_ingestion.metadata_generator import generate
from agent_2_discovery.prompts import SYSTEM
from agent_2_discovery.schemas import Intent
from config import HOME, MODEL
from shared.llm import ask


def run(models, sources, queries):
    HOME.mkdir(exist_ok=True, parents=True)
    records = [read(p) for source in sources for p in select(source)]
    with (HOME / "groq-benchmark.jsonl").open("w", encoding="utf8") as f:
        for model in models:
            for item in [*records, *queries]:
                t = time.perf_counter()
                row = {
                    "model": model,
                    "case": item
                    if isinstance(item, str)
                    else item["common"]["location"],
                }
                try:
                    if isinstance(item, str):
                        row["intent"] = ask(SYSTEM, item, Intent, model).model_dump()
                    else:
                        draft = generate(item, model)
                        row["fields"] = draft["business_context"]
                        row["evidence"] = draft["signals"]
                except (ValueError, OSError, RuntimeError, KeyError) as exc:
                    row["error"] = str(exc)
                row["seconds"] = round(time.perf_counter() - t, 2)
                row["available_mb_after"] = psutil.virtual_memory().available // 1048576
                print(
                    row["model"],
                    row["case"],
                    row["seconds"],
                    row.get("error", ""),
                    flush=True,
                )
                f.write(json.dumps(row) + "\n")
                f.flush()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--models", nargs="+", default=[MODEL])
    p.add_argument("--source", action="append", required=True)
    p.add_argument("--query", action="append", default=[])
    args = p.parse_args()
    run(args.models, args.source, args.query)
