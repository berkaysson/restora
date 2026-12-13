"""E16: PDFium thread-safe değil; tüm pypdfium2 çağrıları PDFIUM_LOCK ile seri olmalı.

Gerçek PDFium yarışı rastlantısal olduğu için testte pypdfium2 bir sahte ile
değiştirilir: sahte, aynı anda kaç thread'in "içeride" olduğunu sayar.
"""

import asyncio
import threading
import time

import pytest
from PIL import Image

from engine import preprocessor


class _ConcurrencyProbe:
    def __init__(self) -> None:
        self.active = 0
        self.peak = 0
        self._lock = threading.Lock()

    def enter(self) -> None:
        with self._lock:
            self.active += 1
            self.peak = max(self.peak, self.active)

    def leave(self) -> None:
        with self._lock:
            self.active -= 1


@pytest.fixture
def probe(monkeypatch) -> _ConcurrencyProbe:
    probe = _ConcurrencyProbe()

    class FakePage:
        def render(self, scale):
            time.sleep(0.02)  # çakışma penceresi
            return self

        def to_pil(self):
            return Image.new("RGB", (4, 4))

    class FakePdf:
        def __init__(self, _path):
            probe.enter()
            time.sleep(0.01)

        def __len__(self):
            return 10

        def __getitem__(self, _index):
            return FakePage()

        def close(self):
            probe.leave()

    monkeypatch.setattr(preprocessor.pdfium, "PdfDocument", FakePdf)
    return probe


def test_concurrent_pdf_operations_never_overlap(probe, tmp_path):
    pdf_path = str(tmp_path / "kitap.pdf")

    async def scenario() -> None:
        await asyncio.gather(
            *(preprocessor.extract_pdf_page(pdf_path, n) for n in range(1, 7)),
            preprocessor.get_pdf_page_count(pdf_path),
            preprocessor.convert_pdf_to_image(pdf_path),
            asyncio.to_thread(preprocessor.count_pdf_pages, pdf_path),
        )

    asyncio.run(scenario())

    assert probe.peak == 1
    assert probe.active == 0


def test_document_is_closed_when_page_is_out_of_range(probe, tmp_path):
    with pytest.raises(ValueError):
        asyncio.run(preprocessor.extract_pdf_page(str(tmp_path / "kitap.pdf"), 99))
    assert probe.active == 0


def test_upload_page_count_uses_the_lock(probe, tmp_path):
    from application.use_cases.upload_document import UploadDocumentUseCase

    use_case = UploadDocumentUseCase(None, None, None)
    with preprocessor.PDFIUM_LOCK:
        result = {}
        worker = threading.Thread(
            target=lambda: result.setdefault("n", use_case._get_page_count(str(tmp_path / "a.pdf")))
        )
        worker.start()
        worker.join(timeout=0.2)
        assert worker.is_alive(), "kilit tutulurken sayfa sayımı beklemeliydi"
    worker.join(timeout=5)
    assert result["n"] == 10
