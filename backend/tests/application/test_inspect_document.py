import asyncio

import pytest

from application.use_cases.inspect_document import InspectDocumentUseCase
from domain.exceptions.business_exceptions import UnreadableDocumentException
from infrastructure.pdf.pdfium_rasterizer import PdfiumRasterizer
from tests.fakes import FakeLogger


def _page_count(filename: str, content: bytes) -> int:
    use_case = InspectDocumentUseCase(rasterizer=PdfiumRasterizer(FakeLogger()))
    return asyncio.run(use_case.execute(filename, content)).page_count


def test_counts_the_pages_of_a_pdf(pdf_bytes):
    assert _page_count("kitap.PDF", pdf_bytes) == 3


def test_an_image_is_one_page(png_bytes):
    assert _page_count("sayfa.png", png_bytes) == 1


def test_rejects_unsupported_extension():
    with pytest.raises(ValueError):
        _page_count("notlar.txt", b"x")


def test_reports_an_unreadable_pdf():
    with pytest.raises(UnreadableDocumentException):
        _page_count("bozuk.pdf", b"not a pdf")
