"""Turn what the models find on a page into the contract's layout."""

import logging
import time
from typing import List, Tuple

from PIL import Image

from restora_surya.batcher import GpuBatcher

from . import models

log = logging.getLogger(__name__)

#: One page at a time: a page's lines already fill the recognition batches.
OCR_BATCH_SIZE = 1

#: PP-DocLayoutV3's labels in the words the app already knows from Surya.
LABELS = {
    "algorithm": "Code",
    "chart": "Figure",
    "content": "TableOfContents",
    "display_formula": "Equation",
    "doc_title": "SectionHeader",
    "figure_title": "Caption",
    "footer": "PageFooter",
    "footer_image": "Picture",
    "footnote": "Footnote",
    "header": "PageHeader",
    "header_image": "Picture",
    "image": "Picture",
    "inline_formula": "Equation",
    "paragraph_title": "SectionHeader",
    "seal": "Picture",
    "table": "Table",
    "vision_footnote": "Caption",
}


def layout_label(label: str, bbox: List[float], height: int) -> str:
    if label == "number":  # a page number, above or below the text
        return "PageHeader" if (bbox[1] + bbox[3]) / 2 < height / 2 else "PageFooter"
    return LABELS.get(label, "Text")


def _center(line: dict) -> Tuple[float, float]:
    x1, y1, x2, y2 = line["bbox"]
    return (x1 + x2) / 2, (y1 + y2) / 2


def _top_to_bottom(lines: List[dict]) -> List[dict]:
    """Pieces of one printed line go left to right."""
    rows: List[Tuple[float, List[dict]]] = []
    for line in sorted(lines, key=lambda l: _center(l)[1]):
        y = _center(line)[1]
        if rows and y - rows[-1][0] < 0.5 * (line["bbox"][3] - line["bbox"][1]):
            rows[-1][1].append(line)
        else:
            rows.append((y, [line]))
    return [line for _, row in rows for line in sorted(row, key=lambda l: l["bbox"][0])]


def reading_order(lines: List[dict], blocks: List[dict]) -> List[dict]:
    """Label the lines with the blocks they lie in, and sort them as they are read.

    ``blocks`` are in reading order. A line outside every block goes before
    the first block that starts below it.
    """
    groups: dict = {}
    for line in lines:
        x, y = _center(line)
        inside = [
            block
            for block in blocks
            if block["bbox"][0] <= x <= block["bbox"][2] and block["bbox"][1] <= y <= block["bbox"][3]
        ]
        line["layout_labels"] = [block["label"] for block in inside]
        if inside:
            line["position"] = inside[0]["position"]
            key = (line["position"], 1)
        else:
            below = [block["position"] for block in blocks if block["bbox"][1] > y]
            line["position"] = min(below, default=len(blocks))
            key = (line["position"], 0)
        groups.setdefault(key, []).append(line)
    return [line for key in sorted(groups) for line in _top_to_bottom(groups[key])]


def build_layout(found_lines: list, found_blocks: list, width: int, height: int) -> dict:
    """``found_lines``: (text, confidence, polygon); ``found_blocks``: (label, confidence, bbox)."""
    blocks = []
    for position, (label, confidence, bbox) in enumerate(found_blocks):
        x1, y1, x2, y2 = bbox
        blocks.append(
            {
                "label": layout_label(label, bbox, height),
                "confidence": confidence,
                "bbox": bbox,
                "polygon": [[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
                "position": position,
            }
        )
    lines = []
    for text, confidence, polygon in found_lines:
        xs, ys = [p[0] for p in polygon], [p[1] for p in polygon]
        lines.append(
            {
                "text": text,
                "confidence": confidence,
                "bbox": [min(xs), min(ys), max(xs), max(ys)],
                "polygon": polygon,
                "chars": [],
                "original_text_good": True,
                "words": [],
            }
        )
    return {
        "text_lines": reading_order(lines, blocks),
        "layout_blocks": blocks,
        "width": width,
        "height": height,
    }


#: The only path to the models: one job (a function) at a time, on a worker thread.
_batcher = GpuBatcher(lambda jobs: [job() for job in jobs], OCR_BATCH_SIZE)


async def warm_up() -> None:
    """DirectML compiles each input shape on first use; do that before the first page."""
    await _batcher.submit(models.engine.warm_up)


async def run_ocr(image_path: str) -> Tuple[str, dict]:
    """Read one page image; returns its text and the contract's ``layout``."""
    with Image.open(image_path) as file:
        image = file.convert("RGB")
    started = time.perf_counter()
    try:
        lines, blocks = await _batcher.submit(lambda: models.engine.read(image))
    except Exception as error:
        log.error("OCR failed: %s", error)
        return f"OCR Error: {error}", {"text_lines": []}
    layout = build_layout(lines, blocks, image.width, image.height)
    log.info(
        "OCR Engine: read %d lines in %.1f s.", len(layout["text_lines"]), time.perf_counter() - started
    )
    return "\n".join(line["text"] for line in layout["text_lines"]), layout
