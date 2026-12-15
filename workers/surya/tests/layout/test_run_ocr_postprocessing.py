"""`restora_surya.ocr.run_ocr` içindeki Surya sonrası işleme için golden testler.

Surya predictor'ları sahte nesnelerle değiştirilir; test edilen şey modelin
çıktısından sonra çalışan kod:
- satır -> layout bloğu eşleştirmesi (`layout_labels`, `position`)
- satır şeması ve `full_text`
- layout bloklarının şeması

Gerçek fixture'larda (`layout_golden_local/`) beklenen değerler üretimde kaydedilmiş
OCR JSON'larından gelir; yani bu test, bugünkü kodun geçmişte üretilen çıktıyla
aynı sonucu verdiğini doğrular. Frontend'in kullandığı alanlar bunlardır
(`text_lines`, `layout_blocks`).
"""

import asyncio
import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from restora_surya import models, ocr

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
LOCAL_CASES = sorted((FIXTURES / "layout_golden_local").glob("*.json"))


def _surya_line(line: dict) -> SimpleNamespace:
    return SimpleNamespace(
        text=line["text"],
        confidence=line["confidence"],
        bbox=line["bbox"],
        polygon=line["polygon"],
    )


def _surya_block(block: dict) -> SimpleNamespace:
    return SimpleNamespace(**block)


def _run(monkeypatch, tmp_path, text_lines, layout_blocks):
    rec_result = SimpleNamespace(text_lines=[_surya_line(l) for l in text_lines])
    layout_result = SimpleNamespace(bboxes=[_surya_block(b) for b in layout_blocks])
    monkeypatch.setattr(models, "det_predictor", object())
    monkeypatch.setattr(models, "rec_predictor", lambda images, det_predictor=None: [rec_result])
    monkeypatch.setattr(models, "layout_predictor", lambda images: [layout_result])

    image_path = tmp_path / "sayfa.png"
    Image.new("RGB", (120, 80), "white").save(image_path)
    return asyncio.run(ocr.run_ocr(str(image_path)))


def test_label_fusion_synthetic(monkeypatch, tmp_path):
    lines = [
        {"text": "başlık", "confidence": 0.9, "bbox": [0, 0, 100, 10], "polygon": []},
        {"text": "iki blokta", "confidence": 0.8, "bbox": [0, 40, 100, 60], "polygon": []},
        {"text": "dışarıda", "confidence": 0.7, "bbox": [0, 500, 100, 510], "polygon": []},
    ]
    blocks = [
        {"label": "SectionHeader", "confidence": 1.0, "bbox": [0, 0, 100, 20], "polygon": [], "position": 1},
        # position 0 olan ilk eşleşme, sonraki bloğun position'ı ile ezilir (mevcut davranış).
        {"label": "Text", "confidence": 1.0, "bbox": [0, 30, 100, 100], "polygon": [], "position": 0},
        {"label": "Caption", "confidence": 1.0, "bbox": [0, 30, 200, 200], "polygon": [], "position": 4},
    ]

    text, layout = _run(monkeypatch, tmp_path, lines, blocks)

    assert text == "başlık\niki blokta\ndışarıda"
    assert [l["layout_labels"] for l in layout["text_lines"]] == [
        ["SectionHeader"],
        ["Text", "Caption"],
        [],
    ]
    assert [l["position"] for l in layout["text_lines"]] == [1, 4, 0]
    assert (layout["width"], layout["height"]) == (120, 80)
    assert set(layout["text_lines"][0]) == {
        "text", "confidence", "bbox", "polygon", "chars",
        "original_text_good", "words", "layout_labels", "position",
    }


@pytest.mark.parametrize("case_path", LOCAL_CASES, ids=[p.stem for p in LOCAL_CASES])
def test_matches_recorded_output(monkeypatch, tmp_path, case_path: Path):
    case = json.loads(case_path.read_text(encoding="utf-8"))

    text, layout = _run(
        monkeypatch, tmp_path, copy.deepcopy(case["text_lines"]), copy.deepcopy(case["layout_blocks"])
    )

    assert layout["text_lines"] == case["text_lines"]
    assert layout["layout_blocks"] == case["layout_blocks"]
    assert layout["blocks"] == case["expected_blocks"]
    assert text == "\n".join(l["text"] for l in case["text_lines"])
