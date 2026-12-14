import asyncio

from application.use_cases.recover_unfinished_pages import RecoverUnfinishedPagesUseCase
from domain.entities.document import Document
from domain.entities.page import Page
from domain.value_objects.document_status import DocumentStatus
from domain.value_objects.ocr_result import LayoutData, OCRResult
from tests.fakes import FakeLogger


def _seed(repository, storage, pdf_bytes, job_id: str, statuses) -> Document:
    file_path = storage.save_file(job_id, "kitap.pdf", pdf_bytes)
    document = Document(id=job_id, filename="kitap.pdf", total_pages=len(statuses), file_path=file_path)
    for number, status in enumerate(statuses, start=1):
        page = Page(document_id=job_id, page_number=number)
        if status == DocumentStatus.COMPLETED:
            page.mark_as_completed(
                f"uploads/{job_id}/pages/page_{number:03d}.png",
                OCRResult(text="metin", confidence=0.9, processing_time=1.0),
                LayoutData(width=1, height=1, blocks=[], lines=[]),
            )
        elif status == DocumentStatus.FAILED:
            page.mark_as_failed("eski hata")
        else:
            page.status = status
        document.pages.append(page)
    repository.save(document)
    return document


def _execute(repository, task_queue, logger=None):
    use_case = RecoverUnfinishedPagesUseCase(repository, task_queue, logger=logger or FakeLogger())
    return asyncio.run(use_case.execute())


def test_requeues_pending_and_processing_pages_only(repository, storage, task_queue, pdf_bytes):
    S = DocumentStatus
    document = _seed(
        repository, storage, pdf_bytes, "job-1",
        [S.COMPLETED, S.PROCESSING, S.PENDING, S.FAILED, S.PENDING],
    )

    report = _execute(repository, task_queue)

    assert report.requeued == 3
    assert report.failed == 0
    assert task_queue.enqueued == [
        ("job-1", 2, document.file_path),
        ("job-1", 3, document.file_path),
        ("job-1", 5, document.file_path),
    ]


def test_processing_pages_are_reset_to_pending(repository, storage, task_queue, pdf_bytes):
    S = DocumentStatus
    _seed(repository, storage, pdf_bytes, "job-1", [S.PROCESSING, S.COMPLETED])

    _execute(repository, task_queue)

    pages = repository.get_by_id("job-1").pages
    assert pages[0].status == S.PENDING
    assert pages[1].status == S.COMPLETED


def test_failed_and_completed_pages_are_untouched(repository, storage, task_queue, pdf_bytes):
    S = DocumentStatus
    _seed(repository, storage, pdf_bytes, "job-1", [S.COMPLETED, S.FAILED])
    repository.calls.clear()

    report = _execute(repository, task_queue)

    assert report.requeued == 0
    assert task_queue.enqueued == []
    assert "save_page" not in repository.calls
    page = repository.get_by_id("job-1").pages[1]
    assert page.error_message == "eski hata"


def test_documents_are_recovered_in_creation_order(repository, storage, task_queue, pdf_bytes):
    S = DocumentStatus
    _seed(repository, storage, pdf_bytes, "job-a", [S.PENDING, S.PENDING])
    _seed(repository, storage, pdf_bytes, "job-b", [S.PENDING])

    _execute(repository, task_queue)

    assert [(job, page) for job, page, _ in task_queue.enqueued] == [
        ("job-a", 1), ("job-a", 2), ("job-b", 1),
    ]


def test_pages_with_missing_source_file_are_marked_failed(
    repository, storage, task_queue, pdf_bytes
):
    S = DocumentStatus
    _seed(repository, storage, pdf_bytes, "job-gone", [S.PROCESSING, S.PENDING])
    _seed(repository, storage, pdf_bytes, "job-ok", [S.PENDING])
    storage.delete_job_directory("job-gone")
    logger = FakeLogger()

    report = _execute(repository, task_queue, logger)

    assert report.requeued == 1
    assert report.failed == 2
    assert [job for job, _, _ in task_queue.enqueued] == ["job-ok"]
    pages = repository.get_by_id("job-gone").pages
    assert all(p.status == S.FAILED for p in pages)
    assert all(p.error_message for p in pages)
    assert any("job-gone" in message for _, message in logger.messages)


def test_nothing_to_recover_logs_nothing(repository, task_queue):
    logger = FakeLogger()

    report = _execute(repository, task_queue, logger)

    assert (report.requeued, report.failed) == (0, 0)
    assert logger.messages == []


def test_running_twice_leaves_page_state_unchanged(repository, storage, task_queue, pdf_bytes):
    """Her açılış yeni, boş bir kuyrukla başlar; tekrar çalıştırmak sayfa durumunu bozmaz."""
    S = DocumentStatus
    _seed(repository, storage, pdf_bytes, "job-1", [S.PROCESSING])

    _execute(repository, task_queue)
    _execute(repository, task_queue)

    assert repository.get_by_id("job-1").pages[0].status == S.PENDING
    assert len(task_queue.enqueued) == 2
