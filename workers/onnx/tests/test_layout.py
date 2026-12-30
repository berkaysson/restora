"""Labels, reading order and the contract's layout, from made-up model output."""

import asyncio

import pytest
from PIL import Image

from restora_onnx import models, ocr
from tests.contract import validate


def line(text, x1, y1, x2, y2):
    return text, 0.9, [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]


def texts(layout):
    return [l["text"] for l in layout["text_lines"]]


def test_two_columns_are_read_one_after_the_other():
    blocks = [("text", 0.9, [0, 0, 100, 100]), ("text", 0.9, [120, 0, 220, 100])]
    lines = [line("R1", 120, 0, 220, 10), line("L2", 0, 20, 100, 30), line("R2", 120, 20, 220, 30), line("L1", 0, 0, 100, 10)]

    layout = ocr.build_layout(lines, blocks, 220, 100)

    assert texts(layout) == ["L1", "L2", "R1", "R2"]
    assert [l["position"] for l in layout["text_lines"]] == [0, 0, 1, 1]
    validate("layout", layout)


def test_pieces_of_one_printed_line_go_left_to_right():
    # The right piece sits a little higher, as on a tilted page.
    lines = [line("13", 80, 8, 90, 18), line("Önsöz", 0, 10, 60, 20), line("next", 0, 30, 60, 40)]

    assert texts(ocr.build_layout(lines, [], 100, 100)) == ["Önsöz", "13", "next"]


def test_a_line_outside_every_block_keeps_its_place():
    blocks = [("text", 0.9, [0, 0, 100, 20]), ("text", 0.9, [0, 60, 100, 80])]
    lines = [line("last", 0, 90, 50, 98), line("second", 0, 62, 50, 72), line("between", 0, 35, 50, 45), line("first", 0, 2, 50, 12)]

    layout = ocr.build_layout(lines, blocks, 100, 100)

    assert texts(layout) == ["first", "between", "second", "last"]
    assert layout["text_lines"][1]["layout_labels"] == []


@pytest.mark.parametrize(
    "label, y, expected",
    [
        ("doc_title", 10, "SectionHeader"),
        ("content", 10, "TableOfContents"),
        ("abstract", 10, "Text"),
        ("something new", 10, "Text"),
        ("number", 10, "PageHeader"),
        ("number", 90, "PageFooter"),
    ],
)
def test_labels_are_the_ones_the_app_knows(label, y, expected):
    assert ocr.layout_label(label, [0, y, 10, y + 5], 100) == expected


class FakeEngine:
    device = "cpu"

    def __init__(self, fails=False):
        self.fails = fails

    def read(self, image):
        if self.fails:
            raise RuntimeError("device removed")
        return [line("merhaba", 1, 1, 9, 5), line("dünya", 1, 6, 9, 9)], [("text", 0.9, [0.0, 0.0, 10.0, 10.0])]


def read_page(tmp_path, monkeypatch, engine):
    monkeypatch.setattr(models, "engine", engine)
    path = tmp_path / "sayfa ğ.png"
    Image.new("L", (10, 12), 255).save(path)
    text, layout = asyncio.run(ocr.run_ocr(str(path)))
    validate("page_result", {"image": str(path), "text": text, "layout": layout})
    return text, layout


def test_run_ocr_returns_the_contract(tmp_path, monkeypatch):
    text, layout = read_page(tmp_path, monkeypatch, FakeEngine())

    assert text == "merhaba\ndünya"
    assert (layout["width"], layout["height"]) == (10, 12)


def test_a_model_failure_is_reported_as_text(tmp_path, monkeypatch):
    text, layout = read_page(tmp_path, monkeypatch, FakeEngine(fails=True))

    assert text == "OCR Error: device removed"
    assert layout == {"text_lines": []}


def test_a_missing_file_is_an_error(monkeypatch):
    monkeypatch.setattr(models, "engine", FakeEngine())
    with pytest.raises(FileNotFoundError):
        asyncio.run(ocr.run_ocr("no such page.png"))
