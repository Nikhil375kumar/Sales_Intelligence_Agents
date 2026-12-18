from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def engine():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)


def recognize(path: Path, index: int) -> str:
    import pypdfium2 as pdf

    with pdf.PdfDocument(str(path)) as doc:
        page = doc[index]
        image = page.render(scale=min(2, 2100 / max(page.get_size()))).to_numpy().copy()
        lines, _ = engine()(image)
        engine.cache_clear()
        if not lines:
            raise ValueError(f"No OCR evidence on page {index + 1}")
        return " ".join(line[1] for line in lines)
