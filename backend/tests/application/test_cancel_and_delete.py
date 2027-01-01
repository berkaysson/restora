import asyncio
from pathlib import Path

import pytest

from application.use_cases.cancel_document import CancelDocumentUseCase
from application.use_cases.delete_document import DeleteDocumentUseCase
from application.use_cases.get_document import GetDocumentUseCase
from application.use_cases.list_documents import ListDocumentsUseCase
from domain.entities.document import Document
from domain.exceptions.business_exceptions import DocumentNotFoundException
from tests.fakes import FakeLogger


def _seed(repository, storage, job_id: str = "job-1") -> Document:
    file_path = storage.save_file(job_id, "sayfa.png", b"x")
    document = Document(id=job_id, filename="sayfa.png", total_pages=1, file_path=file_path)
    repository.save(document)
    return document


class TestCancel:
    def test_cancels_queue_deletes_files_and_record(
        self, repository, storage, task_queue, notifications
    ):
        document = _seed(repository, storage)
        use_case = CancelDocumentUseCase(repository, storage, task_queue, notifications, logger=FakeLogger())

        asyncio.run(use_case.execute(document.id))

        assert task_queue.cancelled == [document.id]
        assert not Path(document.file_path).parent.exists()
        assert repository.get_by_id(document.id) is None
        assert notifications.events() == ["job_cancelled"]

    def test_unknown_document_raises(self, repository, storage, task_queue):
        use_case = CancelDocumentUseCase(repository, storage, task_queue, logger=FakeLogger())
        with pytest.raises(DocumentNotFoundException):
            asyncio.run(use_case.execute("yok"))
        assert task_queue.cancelled == []


class TestDelete:
    def test_deletes_files_and_record(self, repository, storage, task_queue):
        document = _seed(repository, storage)
        use_case = DeleteDocumentUseCase(repository, storage, task_queue, logger=FakeLogger())

        assert asyncio.run(use_case.execute(document.id)) is True
        assert task_queue.cancelled == [document.id]
        assert not Path(document.file_path).parent.exists()
        assert repository.get_by_id(document.id) is None

    def test_storage_failure_returns_false_and_keeps_record(self, repository, storage):
        document = _seed(repository, storage)

        def boom(_job_id: str) -> None:
            raise OSError("dosya kilitli")

        storage.delete_job_directory = boom
        use_case = DeleteDocumentUseCase(repository, storage, logger=FakeLogger())

        assert asyncio.run(use_case.execute(document.id)) is False
        assert repository.get_by_id(document.id) is not None


class TestQueries:
    def test_get_document(self, repository, storage):
        document = _seed(repository, storage)
        dto = asyncio.run(GetDocumentUseCase(repository, storage, logger=FakeLogger()).execute(document.id))
        assert dto.id == document.id

    def test_get_missing_document_returns_none(self, repository, storage):
        assert asyncio.run(GetDocumentUseCase(repository, storage, logger=FakeLogger()).execute("yok")) is None

    def test_list_documents(self, repository, storage):
        _seed(repository, storage, "a")
        _seed(repository, storage, "b")
        dtos = asyncio.run(ListDocumentsUseCase(repository).execute())
        assert sorted(d.id for d in dtos) == ["a", "b"]
