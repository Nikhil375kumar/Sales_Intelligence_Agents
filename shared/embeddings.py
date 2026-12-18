"""Sentence Transformers MiniLM via CPU ONNX with masked mean pooling."""

from functools import lru_cache

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from config import CROSS, EMBED, HOME


@lru_cache(maxsize=2)
def load(name: str):
    base = HOME / name
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    model = ort.InferenceSession(
        str(base / "model_quint8_avx2.onnx"),
        options,
        providers=["CPUExecutionProvider"],
    )
    tokenizer = Tokenizer.from_file(str(base / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=256 if name == EMBED else 512)
    tokenizer.enable_padding()
    return model, tokenizer


def passages(text: str) -> list[str]:
    """Token windows retain later evidence in long documents."""
    _, tokenizer = load(EMBED)
    encoding = tokenizer.encode(text)
    return [tokenizer.decode(part.ids) for part in [encoding, *encoding.overflowing]]


def infer(texts: list, name: str = EMBED) -> np.ndarray:
    model, tok = load(name)
    batches = []
    for start in range(0, len(texts), 8):
        tokens = tok.encode_batch(texts[start : start + 8])
        feed = {
            key: np.asarray([getattr(t, prop) for t in tokens], dtype=np.int64)
            for key, prop in (
                ("input_ids", "ids"),
                ("attention_mask", "attention_mask"),
                ("token_type_ids", "type_ids"),
            )
        }
        raw = model.run(None, {x.name: feed[x.name] for x in model.get_inputs()})[0]
        if name == CROSS:
            batches.append(raw.ravel())
        else:
            vec = (raw * feed["attention_mask"][:, :, None]).sum(1)
            batches.append(
                (
                    vec / np.maximum(np.linalg.norm(vec, axis=1, keepdims=True), 1e-12)
                ).astype("float32")
            )
    return np.concatenate(batches)
