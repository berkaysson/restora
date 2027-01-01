import asyncio
import os

import pytest

from application.use_cases.reprocess_document import ReprocessDocumentUseCase
from domain.entities.document import Document
from domain.entities.page import Page
from domain.exceptions.business_exceptions import DocumentNotFoundException
from domain.value_objects.document_status import DocumentStatus
from tests.fakes import FakeLogger


def _seed(repository, storage, pdf_bytes, total_pages: int = 3) -> Document:
    job_id = "job-1"
    file_path = storage.save_file(job_id, "kitap.pdf", pdf_bytes)
    document = Document(id=job_id, filename="kitap.pdf", total_pages=total_pages, file_path=file_path)
    document.pages = [Page(document_id=job_id, page_number=i) for i in range(1, total_pages + 1)]
    repository.save(document)
    return document


def _write_ocr_json(storage, job_id: str, page_number: int, text: str) -> None:
    storage.save_json(
        job_id,
        f"pages/page_{page_number:03d}_ocr.json",
        {
            "text": text,
            "confidence": 0.8,
            "processing_time": 2.0,
            "layout": {"width": 10, "height": 20, "blocks": [], "lines": []},
        },
    )


def _execute(repository, storage, task_queue, job_id: str):
    return asyncio.run(ReprocessDocumentUseCase(repository, storage, task_queue, logger=FakeLogger()).execute(job_id))


def test_recovers_existing_pages_and_enqueues_missing(
    repository, storage, task_queue, pdf_bytes
):
    document = _seed(repository, storage, pdf_bytes)
    _write_ocr_json(storage, document.id, 1, "birinci")
    _write_ocr_json(storage, document.id, 3, "üçüncü")

    dto = _execute(repository, storage, task_queue, document.id)

    assert dto.processed_pages == 2
    assert dto.status == DocumentStatus.PROCESSING
    assert [page for _, page, _ in task_queue.enqueued] == [2]
    saved = repository.get_by_id(document.id)
    assert saved.pages[0].ocr_result.text == "birinci"
    assert saved.pages[0].image_path == ""  # page_001.png yok
    assert saved.pages[1].status == DocumentStatus.PENDING


def test_fully_recovered_document_needs_no_ocr(repository, storage, task_queue, pdf_bytes):
    document = _seed(repository, storage, pdf_bytes)
    for page_number in (1, 2, 3):
        _write_ocr_json(storage, document.id, page_number, f"sayfa {page_number}")

    dto = _execute(repository, storage, task_queue, document.id)

    assert dto.status == DocumentStatus.COMPLETED
    assert task_queue.enqueued == []


def test_image_path_is_set_when_page_image_exists(repository, storage, task_queue, pdf_bytes):
    document = _seed(repository, storage, pdf_bytes, total_pages=1)
    _write_ocr_json(storage, document.id, 1, "metin")
    with open(storage.get_page_image_path(document.id, 1), "wb") as f:
        f.write(b"png")

    _execute(repository, storage, task_queue, document.id)

    page = repository.get_by_id(document.id).pages[0]
    assert page.image_path == "uploads/job-1/pages/page_001.png"


def test_missing_page_image_of_an_image_upload_is_created(
    repository, storage, task_queue, png_bytes
):
    file_path = storage.save_file("job-1", "sayfa.png", png_bytes)
    document = Document(id="job-1", filename="sayfa.png", total_pages=1, file_path=file_path)
    document.pages = [Page(document_id="job-1", page_number=1)]
    repository.save(document)
    _write_ocr_json(storage, document.id, 1, "metin")

    _execute(repository, storage, task_queue, document.id)

    page = repository.get_by_id(document.id).pages[0]
    assert (storage.base_dir.parent / page.image_path).read_bytes() == png_bytes
    assert task_queue.enqueued == []


def test_corrupt_json_is_reprocessed(repository, storage, task_queue, pdf_bytes):
    document = _seed(repository, storage, pdf_bytes, total_pages=1)
    with open(storage.get_page_ocr_path(document.id, 1), "w", encoding="utf-8") as f:
        f.write("{bozuk")

    _execute(repository, storage, task_queue, document.id)

    assert [page for _, page, _ in task_queue.enqueued] == [1]


def test_missing_source_file_raises(repository, storage, task_queue, pdf_bytes):
    document = _seed(repository, storage, pdf_bytes)
    os.remove(document.file_path)
    with pytest.raises(FileNotFoundError):
        _execute(repository, storage, task_queue, document.id)


def test_unknown_document_raises(repository, storage, task_queue):
    with pytest.raises(DocumentNotFoundException):
        _execute(repository, storage, task_queue, "yok")


def test_recovered_confidence_is_derived_from_lines_not_stored_value(
    repository, storage, task_queue, pdf_bytes
):
    """Eski JSON'larda sabit 0.95 yazılı; geri yüklerken satırlardan hesaplanır (E9)."""
    document = _seed(repository, storage, pdf_bytes, total_pages=1)
    storage.save_json(
        document.id,
        "pages/page_001_ocr.json",
        {
            "text": "a\nb",
            "confidence": 0.95,
            "processing_time": 4.5,
            "layout": {
                "width": 10, "height": 20, "blocks": [],
                "lines": [{"text": "a", "confidence": 0.5}, {"text": "b", "confidence": 0.7}],
            },
        },
    )

    _execute(repository, storage, task_queue, document.id)

    result = repository.get_by_id(document.id).pages[0].ocr_result
    assert result.confidence == pytest.approx(0.6)
    assert result.processing_time == 4.5
