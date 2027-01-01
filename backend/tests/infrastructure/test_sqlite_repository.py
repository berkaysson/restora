import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from domain.entities.document import Document
from domain.entities.page import Page
from domain.value_objects.document_status import DocumentStatus
from domain.value_objects.ocr_result import LayoutData, OCRResult
from infrastructure.database.sqlite_document_repository import SqliteDocumentRepository


def _document(job_id: str = "job-1", pages: int = 2) -> Document:
    document = Document(id=job_id, filename="kitap.pdf", total_pages=pages, file_path="/x/kitap.pdf")
    document.pages = [Page(document_id=job_id, page_number=i) for i in range(1, pages + 1)]
    return document


def _completed_page(job_id: str = "job-1", page_number: int = 1) -> Page:
    page = Page(document_id=job_id, page_number=page_number)
    page.mark_as_completed(
        "uploads/job-1/pages/page_001.png",
        OCRResult(text="Çığır açan şövalye", confidence=0.87, processing_time=3.2),
        LayoutData(
            width=1000,
            height=1500,
            blocks=[{"label": "Text", "bbox": [0, 0, 10, 10], "position": 1}],
            lines=[{"text": "Çığır açan şövalye", "bbox": [0, 0, 10, 5], "confidence": 0.87}],
        ),
    )
    return page


@pytest.fixture
def repo(sqlite_repo) -> SqliteDocumentRepository:
    return sqlite_repo


def test_save_and_get_roundtrip(repo):
    repo.save(_document())

    loaded = repo.get_by_id("job-1")

    assert loaded.filename == "kitap.pdf"
    assert loaded.total_pages == 2
    assert loaded.status == DocumentStatus.PENDING
    assert [p.page_number for p in loaded.pages] == [1, 2]
    assert all(p.status == DocumentStatus.PENDING for p in loaded.pages)


def test_get_missing_returns_none(repo):
    assert repo.get_by_id("yok") is None


def test_save_page_persists_ocr_and_layout_with_unicode(repo):
    repo.save(_document())
    repo.save_page(_completed_page())

    page = repo.get_by_id("job-1").pages[0]

    assert page.status == DocumentStatus.COMPLETED
    assert page.ocr_result == OCRResult("Çığır açan şövalye", 0.87, 3.2)
    assert page.layout_data.width == 1000
    assert page.layout_data.blocks[0]["label"] == "Text"
    assert page.layout_data.lines[0]["text"] == "Çığır açan şövalye"


def test_save_page_does_not_touch_other_pages(repo):
    repo.save(_document())
    repo.save_page(_completed_page(page_number=1))

    pages = repo.get_by_id("job-1").pages
    assert [p.status for p in pages] == [DocumentStatus.COMPLETED, DocumentStatus.PENDING]


def test_failed_page_keeps_error(repo):
    repo.save(_document())
    page = Page(document_id="job-1", page_number=2)
    page.mark_as_failed("bellek yetersiz")
    repo.save_page(page)

    assert repo.get_by_id("job-1").pages[1].error_message == "bellek yetersiz"


def test_update_document_progress(repo):
    repo.save(_document())
    repo.update_document_progress("job-1", 2, DocumentStatus.COMPLETED)

    loaded = repo.get_by_id("job-1")
    assert loaded.processed_pages == 2
    assert loaded.status == DocumentStatus.COMPLETED


def test_save_upserts_existing_document(repo):
    document = _document()
    repo.save(document)
    document.processed_pages = 1
    document.mark_as_processing()
    repo.save(document)

    loaded = repo.get_by_id("job-1")
    assert loaded.processed_pages == 1
    assert loaded.status == DocumentStatus.PROCESSING


def test_list_all_returns_documents_without_pages(repo):
    repo.save(_document("a"))
    repo.save(_document("b"))

    documents = repo.list_all()

    assert sorted(d.id for d in documents) == ["a", "b"]
    assert all(d.pages == [] for d in documents)


def test_get_summary_has_no_pages(repo):
    repo.save(_document())
    repo.update_document_progress("job-1", 1, DocumentStatus.PROCESSING)

    summary = repo.get_summary("job-1")

    assert summary.pages == []
    assert summary.total_pages == 2
    assert summary.processed_pages == 1
    assert summary.status == DocumentStatus.PROCESSING
    assert summary.file_path == "/x/kitap.pdf"


def test_get_summary_missing_returns_none(repo):
    assert repo.get_summary("yok") is None


def test_get_page(repo):
    repo.save(_document())
    repo.save_page(_completed_page())

    page = repo.get_page("job-1", 1)

    assert page.status == DocumentStatus.COMPLETED
    assert page.ocr_result.text == "Çığır açan şövalye"
    assert repo.get_page("job-1", 2).status == DocumentStatus.PENDING
    assert repo.get_page("job-1", 3) is None
    assert repo.get_page("yok", 1) is None


def test_count_completed_pages(repo):
    repo.save(_document("a", pages=3))
    repo.save(_document("b", pages=2))
    repo.save_page(_completed_page("a", 1))
    repo.save_page(_completed_page("a", 3))
    repo.save_page(_completed_page("b", 1))
    failed = Page(document_id="a", page_number=2)
    failed.mark_as_failed("hata")
    repo.save_page(failed)

    assert repo.count_completed_pages("a") == 2
    assert repo.count_completed_pages("b") == 1
    assert repo.count_completed_pages("yok") == 0


def test_delete_removes_document(repo):
    repo.save(_document())
    repo.delete("job-1")
    assert repo.get_by_id("job-1") is None


def test_delete_removes_page_rows(repo, sqlite_db):
    repo.save(_document())
    repo.delete("job-1")

    with sqlite3.connect(sqlite_db) as conn:
        orphans = conn.execute(
            "SELECT COUNT(*) FROM processed_pages WHERE document_id = 'job-1'"
        ).fetchone()[0]
    assert orphans == 0


def test_delete_keeps_pages_of_other_documents(repo):
    repo.save(_document("a"))
    repo.save(_document("b"))
    repo.delete("a")

    assert len(repo.get_by_id("b").pages) == 2


def test_save_page_for_deleted_document_is_rejected(repo):
    """Silinmiş bir dokümana sayfa yazılamaz; eskiden sessizce yetim satır oluşuyordu."""
    repo.save(_document())
    repo.delete("job-1")

    with pytest.raises(sqlite3.IntegrityError):
        repo.save_page(_completed_page())


def test_list_unfinished_pages_returns_pending_and_processing_with_file_path(repo):
    document = _document(pages=4)
    document.pages[0] = _completed_page()
    document.pages[1].mark_as_processing()
    document.pages[3].mark_as_failed("hata")
    repo.save(document)

    unfinished = repo.list_unfinished_pages()

    assert [(p.page_number, p.status) for p, _ in unfinished] == [
        (2, DocumentStatus.PROCESSING),
        (3, DocumentStatus.PENDING),
    ]
    assert all(path == "/x/kitap.pdf" for _, path in unfinished)


def test_list_unfinished_pages_orders_by_document_creation_then_page(repo):
    # Aynı saniyede oluşturulan dokümanlar ekleme sırasını korumalı
    repo.save(_document("z-first", pages=2))
    repo.save(_document("a-second", pages=1))

    unfinished = repo.list_unfinished_pages()

    assert [(p.document_id, p.page_number) for p, _ in unfinished] == [
        ("z-first", 1), ("z-first", 2), ("a-second", 1),
    ]


def test_list_unfinished_pages_empty_when_all_done(repo):
    document = _document(pages=1)
    document.pages[0] = _completed_page()
    repo.save(document)

    assert repo.list_unfinished_pages() == []


def test_count_finished_pages_counts_completed_and_failed(repo):
    repo.save(_document("a", pages=4))
    repo.save_page(_completed_page("a", 1))
    repo.save_page(_completed_page("a", 3))
    failed = Page(document_id="a", page_number=2)
    failed.mark_as_failed("hata")
    repo.save_page(failed)

    assert repo.count_finished_pages("a") == (2, 1)
    assert repo.count_finished_pages("yok") == (0, 0)


def test_timestamps_are_read_as_utc(repo):
    """The UI turns them into local time, which needs the time zone."""
    repo.save(_document())
    document = repo.get_by_id("job-1")
    now = datetime.now(timezone.utc)
    for timestamp in (document.created_at, document.updated_at):
        assert timestamp.utcoffset() == timedelta(0)
        assert abs(now - timestamp) < timedelta(minutes=1)


def test_the_chosen_engine_is_kept(repo):
    document = _document()
    document.engine = "fast"
    repo.save(document)
    repo.save(repo.get_by_id("job-1"))
    assert repo.get_by_id("job-1").engine == repo.get_summary("job-1").engine == "fast"
