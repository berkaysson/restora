"""Ortak test kurulumu.

OCR ayrı süreçte (workers/surya) çalışır; backend torch/Surya import etmez. Use case
testleri `FakeOCREngine` kullanır; `WorkerOcrEngine` testleri gerçek protokol döngüsünü
sahte bir OCR ile alt süreçte çalıştırır. Böylece testler GPU/torch gerektirmez.
"""

from pathlib import Path

import pytest

import database

from tests.fakes import (
    FakeNotificationService,
    FakeOCREngine,
    FakeTaskQueue,
    InMemoryDocumentRepository,
)
from tests.samples import make_image, make_pdf


@pytest.fixture
def repository() -> InMemoryDocumentRepository:
    return InMemoryDocumentRepository()


@pytest.fixture
def task_queue() -> FakeTaskQueue:
    return FakeTaskQueue()


@pytest.fixture
def notifications() -> FakeNotificationService:
    return FakeNotificationService()


@pytest.fixture
def ocr_engine() -> FakeOCREngine:
    return FakeOCREngine()


@pytest.fixture
def storage(tmp_path: Path):
    from infrastructure.storage.local_file_storage import LocalFileStorage

    return LocalFileStorage(base_dir=str(tmp_path / "uploads"))


@pytest.fixture
def sqlite_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Geçici bir SQLite dosyası oluşturur ve `database.DB_NAME`'i ona yönlendirir."""
    db_path = tmp_path / "restora_test.db"
    monkeypatch.setattr(database, "DB_NAME", str(db_path))
    database.init_db()
    return db_path


@pytest.fixture
def sqlite_repo(sqlite_db):
    """Geçici DB'ye bağlı gerçek repository; test sonunda bağlantısını kapatır."""
    from infrastructure.database.sqlite_document_repository import SqliteDocumentRepository

    repo = SqliteDocumentRepository()
    yield repo
    repo.close()


@pytest.fixture
def pdf_bytes() -> bytes:
    return make_pdf(pages=3)


@pytest.fixture
def png_bytes() -> bytes:
    return make_image()
