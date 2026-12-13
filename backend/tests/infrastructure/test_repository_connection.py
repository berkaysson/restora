"""Repository'nin kalıcı bağlantı davranışı (E14 / 4a)."""

import threading

import database
from domain.entities.document import Document
from domain.entities.page import Page
from domain.value_objects.document_status import DocumentStatus
from domain.value_objects.ocr_result import LayoutData, OCRResult


def _document(job_id: str, pages: int = 1) -> Document:
    document = Document(id=job_id, filename="k.pdf", total_pages=pages, file_path="/k.pdf")
    document.pages = [Page(document_id=job_id, page_number=i) for i in range(1, pages + 1)]
    return document


def test_opens_a_single_connection_for_many_calls(sqlite_repo, monkeypatch):
    opened = []
    original = database.get_db_connection

    def counting(*args, **kwargs):
        opened.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(database, "get_db_connection", counting)

    sqlite_repo.save(_document("a"))
    for _ in range(10):
        sqlite_repo.get_summary("a")
        sqlite_repo.get_page("a", 1)
        sqlite_repo.count_completed_pages("a")

    assert len(opened) == 1


def test_close_then_reuse_reopens(sqlite_repo):
    sqlite_repo.save(_document("a"))
    sqlite_repo.close()
    sqlite_repo.close()  # iki kez kapatmak güvenli
    assert sqlite_repo.get_summary("a") is not None


def test_failed_write_rolls_back_and_connection_stays_usable(sqlite_repo):
    import sqlite3

    import pytest

    sqlite_repo.save(_document("a"))
    orphan = Page(document_id="yok", page_number=1)
    with pytest.raises(sqlite3.IntegrityError):
        sqlite_repo.save_page(orphan)

    sqlite_repo.update_document_progress("a", 1, DocumentStatus.COMPLETED)
    assert sqlite_repo.get_summary("a").status == DocumentStatus.COMPLETED


def test_concurrent_use_from_threads(sqlite_repo):
    """Kuyruk ve API farklı thread'lerden aynı repository'yi kullanabilir."""
    job_ids = [f"job-{i}" for i in range(8)]
    for job_id in job_ids:
        sqlite_repo.save(_document(job_id, pages=5))

    errors = []

    def work(job_id: str) -> None:
        try:
            for page_number in range(1, 6):
                page = sqlite_repo.get_page(job_id, page_number)
                page.mark_as_completed(
                    "x.png", OCRResult("t", 0.9, 0.1), LayoutData(1, 1)
                )
                sqlite_repo.save_page(page)
                done = sqlite_repo.count_completed_pages(job_id)
                sqlite_repo.update_document_progress(job_id, done, DocumentStatus.PROCESSING)
        except Exception as exc:  # pragma: no cover - hata durumunda raporlanır
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(j,)) for j in job_ids]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert all(sqlite_repo.count_completed_pages(j) == 5 for j in job_ids)
    assert all(sqlite_repo.get_summary(j).processed_pages == 5 for j in job_ids)
