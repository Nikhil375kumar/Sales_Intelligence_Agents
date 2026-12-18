"""Download local CPU models explicitly before offline use."""

import argparse
from pathlib import Path

import requests

from config import CROSS, EMBED, HOME


def fetch(repo: str) -> None:
    target = HOME / repo.split("/")[-1]
    target.mkdir(parents=True, exist_ok=True)
    for name in ["tokenizer.json", "onnx/model_quint8_avx2.onnx"]:
        path = target / Path(name).name
        if path.exists():
            continue
        print("Downloading", name, flush=True)
        with requests.get(
            f"https://huggingface.co/{repo}/resolve/main/{name}",
            stream=True,
            timeout=(15, 120),
        ) as response:
            response.raise_for_status()
            temp = path.with_suffix(".part")
            with temp.open("wb") as f:
                for chunk in response.iter_content(262144):
                    f.write(chunk)
            temp.replace(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cross", action="store_true")
    args = parser.parse_args()
    fetch("sentence-transformers/" + EMBED)
    if args.cross:
        fetch("cross-encoder/" + CROSS)
