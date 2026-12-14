import asyncio

import pytest

from infrastructure.ocr import surya_ocr_engine
from infrastructure.ocr.surya_ocr_engine import SuryaOCREngine


def _run_with_layout(monkeypatch, layout):
    async def fake_process_page(image_path):
        return image_path, "metin", layout

    monkeypatch.setattr(surya_ocr_engine, "surya_process_page", fake_process_page)
    return asyncio.run(SuryaOCREngine().process_page("sayfa.png"))


def test_page_confidence_comes_from_surya_lines(monkeypatch):
    layout = {
        "width": 100, "height": 200, "layout_blocks": [],
        "text_lines": [{"text": "a", "confidence": 0.9}, {"text": "b", "confidence": 0.5}],
    }

    _, result, layout_data = _run_with_layout(monkeypatch, layout)

    assert result.confidence == pytest.approx(0.7)
    assert len(layout_data.lines) == 2


def test_page_without_lines_has_zero_confidence(monkeypatch):
    _, result, _ = _run_with_layout(
        monkeypatch, {"width": 1, "height": 1, "layout_blocks": [], "text_lines": []}
    )

    assert result.confidence == 0.0
