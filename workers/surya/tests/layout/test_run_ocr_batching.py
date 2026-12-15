"""`run_ocr` sayfaları Surya'ya toplu verir; her sayfa yine kendi sonucunu alır."""

import asyncio
import time
from types import SimpleNamespace

from PIL import Image

from restora_surya import models, ocr
from restora_surya.batcher import GpuBatcher


def _page(tmp_path, width):
    path = tmp_path / f"sayfa_{width}.png"
    Image.new("RGB", (width, 80), "white").save(path)
    return str(path)


def _line(text):
    return SimpleNamespace(text=text, confidence=0.9, bbox=[0, 0, 50, 10], polygon=[])


def _fake_surya(monkeypatch, batch_sizes, layout_fails=False):
    def rec(images, det_predictor=None):
        time.sleep(0.05)  # keep the GPU busy so the other pages queue up
        batch_sizes.append(len(images))
        return [SimpleNamespace(text_lines=[_line(f"genişlik {im.width}")]) for im in images]

    def layout(images):
        if layout_fails:
            raise RuntimeError("layout çöktü")
        return [
            SimpleNamespace(bboxes=[SimpleNamespace(label="Text", bbox=[0, 0, im.width, 80], polygon=[])])
            for im in images
        ]

    monkeypatch.setattr(models, "det_predictor", object())
    monkeypatch.setattr(models, "rec_predictor", rec)
    monkeypatch.setattr(models, "layout_predictor", layout)
    monkeypatch.setattr(ocr, "_batcher", GpuBatcher(ocr._infer_batch, max_batch=4))


def test_concurrent_pages_are_batched_and_get_their_own_results(monkeypatch, tmp_path):
    batch_sizes = []
    _fake_surya(monkeypatch, batch_sizes)
    widths = [100, 110, 120, 130, 140]

    async def main():
        return await asyncio.gather(*(ocr.run_ocr(_page(tmp_path, w)) for w in widths))

    results = asyncio.run(main())

    assert batch_sizes == [1, 4]
    for width, (text, layout) in zip(widths, results):
        assert text == f"genişlik {width}"
        assert layout["width"] == width
        assert layout["text_lines"][0]["layout_labels"] == ["Text"]


def test_layout_failure_keeps_the_text_of_every_page(monkeypatch, tmp_path):
    _fake_surya(monkeypatch, [], layout_fails=True)

    async def main():
        return await asyncio.gather(*(ocr.run_ocr(_page(tmp_path, w)) for w in (100, 110, 120)))

    for width, (text, layout) in zip((100, 110, 120), asyncio.run(main())):
        assert text == f"genişlik {width}"
        assert layout["layout_blocks"] == []
        assert layout["text_lines"][0]["layout_labels"] == []


def test_recognition_failure_returns_the_error_text(monkeypatch, tmp_path):
    def broken(images, det_predictor=None):
        raise RuntimeError("HIP out of memory")

    monkeypatch.setattr(models, "det_predictor", object())
    monkeypatch.setattr(models, "rec_predictor", broken)
    monkeypatch.setattr(ocr, "_batcher", GpuBatcher(ocr._infer_batch, max_batch=4))

    text, layout = asyncio.run(ocr.run_ocr(_page(tmp_path, 100)))

    assert text == "OCR Error: HIP out of memory"
    assert layout["text_lines"] == []


def test_batch_size_defaults_to_one():
    assert ocr.read_batch_size({}) == 1


def test_batch_size_can_be_raised_from_the_environment():
    assert ocr.read_batch_size({ocr.BATCH_SIZE_ENV: "4"}) == 4


def test_invalid_batch_size_falls_back_to_one():
    assert ocr.read_batch_size({ocr.BATCH_SIZE_ENV: "çok"}) == 1
    assert ocr.read_batch_size({ocr.BATCH_SIZE_ENV: "0"}) == 1
