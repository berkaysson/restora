import asyncio
import json
from pathlib import Path

import pytest
from PIL import Image

from application.use_cases.process_page import ProcessPageUseCase
from domain.entities.document import Document
from domain.entities.page import Page
from domain.value_objects.document_status import DocumentStatus
from infrastructure.pdf.pdfium_rasterizer import PdfiumRasterizer
from tests.fakes import FakeLogger, FakeOCREngine
from tests.samples import make_image, make_rotated_jpeg


def _seed(repository, storage, filename: str, content: bytes, total_pages: int) -> Document:
    job_id = "job-1"
    file_path = storage.save_file(job_id, filename, content)
    document = Document(id=job_id, filename=filename, total_pages=total_pages, file_path=file_path)
    document.pages = [Page(document_id=job_id, page_number=i) for i in range(1, total_pages + 1)]
    repository.save(document)
    return document


def _use_case(repository, storage, ocr_engine, notifications) -> ProcessPageUseCase:
    logger = FakeLogger()
    return ProcessPageUseCase(
        repository, storage, ocr_engine, notifications,
        rasterizer=PdfiumRasterizer(logger), logger=logger,
    )


def _run(repository, storage, ocr_engine, notifications, document: Document, page_number: int):
    use_case = _use_case(repository, storage, ocr_engine, notifications)
    asyncio.run(use_case.execute(document.id, page_number, document.file_path))


def test_single_image_page_completes_document(
    repository, storage, ocr_engine, notifications, png_bytes
):
    document = _seed(repository, storage, "sayfa.png", png_bytes, total_pages=1)

    _run(repository, storage, ocr_engine, notifications, document, 1)

    saved = repository.get_by_id(document.id)
    page = saved.pages[0]
    assert page.status == DocumentStatus.COMPLETED
    assert page.image_path == "uploads/job-1/pages/page_001.png"
    assert page.ocr_result.text == "Merhaba dünya"
    assert saved.status == DocumentStatus.COMPLETED
    assert saved.processed_pages == 1
    assert ocr_engine.calls == [storage.get_page_image_path(document.id, 1)]
    assert notifications.events() == ["page_started", "page_completed"]
    assert notifications.messages[-1][1]["status"] == "completed"


@pytest.mark.parametrize(
    "filename, content",
    [("sayfa.png", make_image()), ("foto.jpg", make_rotated_jpeg())],
)
def test_image_upload_has_its_page_image_on_disk(
    repository, storage, ocr_engine, notifications, filename, content
):
    document = _seed(repository, storage, filename, content, total_pages=1)

    _run(repository, storage, ocr_engine, notifications, document, 1)

    page = repository.get_by_id(document.id).pages[0]
    # image_path is relative to the folder that holds uploads/
    image_file = storage.base_dir.parent / page.image_path
    assert image_file.is_file()
    with Image.open(image_file) as image:
        assert image.format == "PNG"
        # Same pixels as the OCR boxes, and nothing that makes a browser turn them
        assert image.size == (200, 300)
        assert not image.getexif()
    assert Path(document.file_path).read_bytes() == content


def test_unreadable_image_fails_the_page(repository, storage, ocr_engine, notifications):
    document = _seed(repository, storage, "sayfa.png", b"bozuk", total_pages=1)

    _run(repository, storage, ocr_engine, notifications, document, 1)

    assert repository.get_by_id(document.id).pages[0].status == DocumentStatus.FAILED
    assert [p.name for p in (storage.base_dir / document.id / "pages").iterdir()] == []


def test_ocr_json_is_written_with_stable_schema(
    repository, storage, ocr_engine, notifications, png_bytes
):
    document = _seed(repository, storage, "sayfa.png", png_bytes, total_pages=1)

    _run(repository, storage, ocr_engine, notifications, document, 1)

    ocr_json = Path(storage.get_page_ocr_path(document.id, 1))
    data = json.loads(ocr_json.read_text(encoding="utf-8"))
    assert set(data) == {"job_id", "page_number", "text", "confidence", "processing_time", "layout"}
    assert set(data["layout"]) == {"width", "height", "blocks", "lines"}
    assert data["page_number"] == 1
    assert data["confidence"] == 0.95


def test_partial_progress_does_not_complete_document(
    repository, storage, ocr_engine, notifications, pdf_bytes
):
    document = _seed(repository, storage, "kitap.pdf", pdf_bytes, total_pages=3)

    _run(repository, storage, ocr_engine, notifications, document, 2)

    saved = repository.get_by_id(document.id)
    assert saved.processed_pages == 1
    assert saved.status != DocumentStatus.COMPLETED
    assert [p.status for p in saved.pages] == [
        DocumentStatus.PENDING,
        DocumentStatus.COMPLETED,
        DocumentStatus.PENDING,
    ]


def test_pdf_page_is_rasterized_to_permanent_location(
    repository, storage, ocr_engine, notifications, pdf_bytes
):
    document = _seed(repository, storage, "kitap.pdf", pdf_bytes, total_pages=3)

    _run(repository, storage, ocr_engine, notifications, document, 2)

    page_image = Path(storage.get_page_image_path(document.id, 2))
    assert page_image.is_file()
    assert ocr_engine.calls == [str(page_image)]
    # Geçici render dosyası taşınmış olmalı, PDF'in yanında kalmamalı.
    leftovers = list(Path(document.file_path).parent.glob("*_page*.png"))
    assert leftovers == []


def test_all_pages_processed_completes_document(
    repository, storage, ocr_engine, notifications, pdf_bytes
):
    document = _seed(repository, storage, "kitap.pdf", pdf_bytes, total_pages=3)

    for page_number in (3, 1, 2):
        _run(repository, storage, ocr_engine, notifications, document, page_number)

    saved = repository.get_by_id(document.id)
    assert saved.status == DocumentStatus.COMPLETED
    assert saved.processed_pages == 3


def test_ocr_failure_marks_page_failed(repository, storage, notifications, png_bytes):
    document = _seed(repository, storage, "sayfa.png", png_bytes, total_pages=1)
    engine = FakeOCREngine(error=RuntimeError("CUDA out of memory"))

    _run(repository, storage, engine, notifications, document, 1)

    page = repository.get_by_id(document.id).pages[0]
    assert page.status == DocumentStatus.FAILED
    assert "CUDA out of memory" in page.error_message
    assert notifications.events() == ["page_started", "page_failed"]


def test_cancellation_during_ocr_discards_result(
    repository, storage, notifications, png_bytes
):
    document = _seed(repository, storage, "sayfa.png", png_bytes, total_pages=1)

    async def cancel_while_running(_image_path: str) -> None:
        repository.set_status(document.id, DocumentStatus.CANCELLED)

    engine = FakeOCREngine(before_return=cancel_while_running)

    _run(repository, storage, engine, notifications, document, 1)

    page = repository.get_by_id(document.id).pages[0]
    assert page.status == DocumentStatus.PROCESSING
    assert not Path(storage.get_page_ocr_path(document.id, 1)).exists()
    assert notifications.events() == ["page_started"]


def test_deletion_during_ocr_leaves_no_page_rows(
    sqlite_db, sqlite_repo, storage, notifications, png_bytes
):
    """Gerçek SQLite ile: OCR sürerken silinen dokümandan DB'de satır kalmaz."""
    import sqlite3

    repository = sqlite_repo
    document = _seed(repository, storage, "sayfa.png", png_bytes, total_pages=1)

    async def delete_while_running(_image_path: str) -> None:
        repository.delete(document.id)

    engine = FakeOCREngine(before_return=delete_while_running)
    _run(repository, storage, engine, notifications, document, 1)

    with sqlite3.connect(sqlite_db) as conn:
        rows = conn.execute("SELECT COUNT(*) FROM processed_pages").fetchone()[0]
    assert rows == 0
    assert notifications.events() == ["page_started"]


def test_missing_document_is_ignored(repository, storage, ocr_engine, notifications):
    use_case = _use_case(repository, storage, ocr_engine, notifications)
    asyncio.run(use_case.execute("yok", 1, "/yok.pdf"))
    assert ocr_engine.calls == []
    assert notifications.messages == []


def test_repository_access_pattern_per_page(
    repository, storage, ocr_engine, notifications, png_bytes
):
    """E6: sayfa işlenirken dokümanın tüm sayfaları (get_by_id) hiç okunmaz."""
    document = _seed(repository, storage, "sayfa.png", png_bytes, total_pages=1)
    repository.calls.clear()

    _run(repository, storage, ocr_engine, notifications, document, 1)

    assert repository.calls == [
        "get_summary",
        "get_page",
        "save_page",
        "get_summary",
        "save_page",
        "get_summary",
        "count_finished_pages",
        "update_document_progress",
    ]


def test_missing_page_is_ignored(repository, storage, ocr_engine, notifications, png_bytes):
    document = _seed(repository, storage, "sayfa.png", png_bytes, total_pages=1)

    _run(repository, storage, ocr_engine, notifications, document, 5)

    assert ocr_engine.calls == []
    assert notifications.messages == []


def test_progress_with_real_sqlite(sqlite_repo, storage, ocr_engine, notifications, pdf_bytes):
    """Hedefli sorgularla ilerleme ve tamamlanma gerçek SQLite'ta da doğru hesaplanır."""
    repository = sqlite_repo
    document = _seed(repository, storage, "kitap.pdf", pdf_bytes, total_pages=3)

    _run(repository, storage, ocr_engine, notifications, document, 2)
    partial = repository.get_by_id(document.id)
    assert partial.processed_pages == 1
    assert partial.status == DocumentStatus.PENDING

    for page_number in (1, 3):
        _run(repository, storage, ocr_engine, notifications, document, page_number)
    done = repository.get_by_id(document.id)
    assert done.processed_pages == 3
    assert done.status == DocumentStatus.COMPLETED
    assert all(p.status == DocumentStatus.COMPLETED for p in done.pages)


def test_measured_processing_time_is_saved_to_db_and_json(
    repository, storage, notifications, png_bytes
):
    """Motor süreyi 0 döner; use case ölçtüğü süreyi hem DB'ye hem JSON'a yazar (E9)."""

    async def slow(_):
        await asyncio.sleep(0.02)

    document = _seed(repository, storage, "sayfa.png", png_bytes, total_pages=1)

    _run(repository, storage, FakeOCREngine(before_return=slow), notifications, document, 1)

    saved_time = repository.get_by_id(document.id).pages[0].ocr_result.processing_time
    data = json.loads(Path(storage.get_page_ocr_path(document.id, 1)).read_text(encoding="utf-8"))
    assert saved_time >= 0.02
    assert saved_time == data["processing_time"]


# Hatalı sayfalar dokümanı da bitirir -----------------------------------------


def test_single_failed_page_finishes_document_as_failed(
    repository, storage, notifications, png_bytes
):
    """Eskiden doküman sonsuza dek 'işleniyor'da kalıyor, frontend de bekliyordu."""
    document = _seed(repository, storage, "sayfa.png", png_bytes, total_pages=1)
    engine = FakeOCREngine(error=RuntimeError("CUDA out of memory"))

    _run(repository, storage, engine, notifications, document, 1)

    saved = repository.get_summary(document.id)
    assert saved.status == DocumentStatus.FAILED
    assert saved.processed_pages == 0
    event = notifications.messages[-1][1]
    assert event["event"] == "page_failed"
    assert event["error"] == "CUDA out of memory"
    assert (event["processed_pages"], event["failed_pages"], event["total_pages"]) == (0, 1, 1)
    assert event["status"] == "failed"


def test_mixed_results_finish_as_failed_with_completed_count(
    repository, storage, ocr_engine, notifications, pdf_bytes
):
    document = _seed(repository, storage, "kitap.pdf", pdf_bytes, total_pages=2)

    _run(repository, storage, ocr_engine, notifications, document, 1)
    _run(repository, storage, FakeOCREngine(error=RuntimeError("bozuk")), notifications, document, 2)

    saved = repository.get_summary(document.id)
    assert saved.status == DocumentStatus.FAILED
    assert saved.processed_pages == 1
    assert notifications.messages[-1][1]["status"] == "failed"


def test_failed_page_before_others_does_not_finish_document(
    repository, storage, notifications, pdf_bytes
):
    document = _seed(repository, storage, "kitap.pdf", pdf_bytes, total_pages=3)

    _run(repository, storage, FakeOCREngine(error=RuntimeError("bozuk")), notifications, document, 1)

    saved = repository.get_summary(document.id)
    assert saved.status == DocumentStatus.PENDING
    event = notifications.messages[-1][1]
    assert (event["processed_pages"], event["failed_pages"]) == (0, 1)
    assert event["status"] == "pending"


def test_completed_event_reports_failed_count(
    repository, storage, ocr_engine, notifications, pdf_bytes
):
    document = _seed(repository, storage, "kitap.pdf", pdf_bytes, total_pages=2)

    _run(repository, storage, FakeOCREngine(error=RuntimeError("bozuk")), notifications, document, 1)
    _run(repository, storage, ocr_engine, notifications, document, 2)

    event = notifications.messages[-1][1]
    assert event["event"] == "page_completed"
    assert (event["processed_pages"], event["failed_pages"], event["status"]) == (1, 1, "failed")


def test_failure_after_document_deleted_is_ignored(repository, storage, notifications, png_bytes):
    document = _seed(repository, storage, "sayfa.png", png_bytes, total_pages=1)

    async def delete_then_fail(_):
        repository.delete(document.id)

    engine = FakeOCREngine(error=RuntimeError("bozuk"), before_return=delete_then_fail)

    _run(repository, storage, engine, notifications, document, 1)

    assert repository.get_by_id(document.id) is None
    assert notifications.events() == ["page_started"]


def test_a_page_is_read_with_the_engine_of_its_document(
    repository, storage, ocr_engine, notifications, png_bytes
):
    document = _seed(repository, storage, "sayfa.png", png_bytes, total_pages=1)
    document.engine = "accurate"
    repository.save(document)
    _run(repository, storage, ocr_engine, notifications, document, 1)
    assert ocr_engine.engines == ["accurate"]
