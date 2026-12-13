"""Ortak test kurulumu.

`engine` paketi import edildiğinde `engine.models` Surya modellerini (~2 GB) yükler.
Testlerin GPU/torch gerektirmemesi ve hızlı kalması için bu modül, `engine` import
edilmeden önce boş predictor'lara sahip bir stub ile değiştirilir.
"""

import sys
import types
from pathlib import Path

import pytest

_models_stub = types.ModuleType("engine.models")
_models_stub.foundation_predictor = None
_models_stub.rec_predictor = None
_models_stub.det_predictor = None
_models_stub.layout_predictor = None
_models_stub.load_models = lambda: None
sys.modules.setdefault("engine.models", _models_stub)

import database  # noqa: E402

from tests.fakes import (  # noqa: E402
    FakeNotificationService,
    FakeOCREngine,
    FakeTaskQueue,
    InMemoryDocumentRepository,
)
from tests.samples import make_image, make_pdf  # noqa: E402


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
