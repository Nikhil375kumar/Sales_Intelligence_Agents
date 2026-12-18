from pathlib import Path

from pptx import Presentation


def extract(path: Path) -> tuple[dict, dict, dict]:
    deck = Presentation(str(path))
    items = {}
    notes = False
    for number, slide in enumerate(deck.slides, 1):
        lines = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                lines.append(shape.text)
            if shape.has_table:
                lines.extend(
                    " ".join(c.text for c in r.cells) for r in shape.table.rows
                )
            if shape.has_chart:
                for series in shape.chart.series:
                    lines.append(f"{series.name} {list(series.values)}")
        items[f"Slide {number}"] = " ".join(lines)
        if (
            slide.has_notes_slide
            and (frame := slide.notes_slide.notes_text_frame)
            and frame.text.strip()
        ):
            items[f"Notes {number}"] = frame.text
            notes = True
    props = deck.core_properties
    return (
        items,
        {"slide_count": len(deck.slides), "has_speaker_notes": notes},
        {
            "owner": props.author,
            "created_date": str(props.created or ""),
            "updated_date": str(props.modified or ""),
        },
    )
