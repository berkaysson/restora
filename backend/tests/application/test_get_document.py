"""Documents uploaded as an image before their page image was stored."""

import asyncio

import pytest

from application.use_cases.get_document import GetDocumentUseCase
from domain.entities.document import Document
from domain.entities.page import Page
from domain.value_objects.ocr_result import LayoutData, OCRResult
from tests.fakes import FakeLogger

IMAGE_PATH = "uploads/job-1/pages/page_001.png"


def _seed(repository, storage, filename: str, content: bytes, image_path: str) -> Document:
    file_path = storage.save_file("job-1", filename, content)
    document = Document(id="job-1", filename=filename, total_pages=1, file_path=file_path)
    page = Page(document_id="job-1", page_number=1)
    page.mark_as_completed(image_path, OCRResult("metin", 0.9, 1.0), LayoutData(1, 1, [], []))
    document.pages = [page]
    document.mark_as_completed()
    repository.save(document)
    return document


def _get(repository, storage):
    return asyncio.run(
        GetDocumentUseCase(repository, storage, logger=FakeLogger()).execute("job-1")
    )


# "" is what reprocessing stored when the page image was missing.
@pytest.mark.parametrize("stored", [IMAGE_PATH, ""])
def test_missing_page_image_is_created_when_opened(sqlite_repo, storage, png_bytes, stored):
    _seed(sqlite_repo, storage, "sayfa.png", png_bytes, stored)

    dto = _get(sqlite_repo, storage)

    assert dto.pages[0].image_path == IMAGE_PATH
    assert (storage.base_dir.parent / IMAGE_PATH).read_bytes() == png_bytes
    page = sqlite_repo.get_by_id("job-1").pages[0]
    assert page.image_path == IMAGE_PATH
    assert page.ocr_result.text == "metin"


def test_document_opens_when_its_image_is_unreadable(repository, storage):
    _seed(repository, storage, "sayfa.png", b"bozuk", IMAGE_PATH)

    assert _get(repository, storage).pages[0].ocr_result.text == "metin"


def test_pdf_page_is_left_alone(repository, storage, pdf_bytes):
    _seed(repository, storage, "kitap.pdf", pdf_bytes, "")

    assert _get(repository, storage).pages[0].image_path == ""
