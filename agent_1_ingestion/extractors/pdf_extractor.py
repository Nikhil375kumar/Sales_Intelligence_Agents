from pathlib import Path

from pypdf import PdfReader

from .ocr_extractor import recognize


def extract(path: Path) -> tuple[dict, dict, dict]:
    reader = PdfReader(str(path))
    items = {}
    scanned = []
    for i, page in enumerate(reader.pages):
        text = page.extract_text()
        if len(text.strip()) < 25:
            text = recognize(path, i)
            scanned.append(i + 1)
        items[f"Page {i + 1}"] = text
    meta = reader.metadata or {}
    return (
        items,
        {"page_count": len(items), "ocr_pages": scanned, "is_scanned": bool(scanned)},
        {
            "owner": meta.get("/Author", ""),
            "created_date": meta.get("/CreationDate", ""),
            "updated_date": meta.get("/ModDate", ""),
        },
    )
