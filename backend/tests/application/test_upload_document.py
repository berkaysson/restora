import asyncio
from pathlib import Path

import pytest

from application.use_cases.upload_document import UploadDocumentUseCase
from domain.exceptions.business_exceptions import InvalidPageSelectionException
from domain.value_objects.document_status import DocumentStatus
from infrastructure.pdf.pdfium_rasterizer import PdfiumRasterizer
from tests.fakes import FakeLogger


def _use_case(repository, storage, task_queue) -> UploadDocumentUseCase:
    return UploadDocumentUseCase(
        repository, storage, task_queue, rasterizer=PdfiumRasterizer(FakeLogger())
    )


def test_rejects_unsupported_extension(repository, storage, task_queue):
    with pytest.raises(ValueError):
        asyncio.run(_use_case(repository, storage, task_queue).execute("notlar.txt", b"x"))
    assert repository.list_all() == []
    assert task_queue.enqueued == []


def test_image_upload_creates_single_page_and_enqueues_it(
    repository, storage, task_queue, png_bytes
):
    dto = asyncio.run(_use_case(repository, storage, task_queue).execute("SAYFA.PNG", png_bytes))

    assert dto.total_pages == 1
    assert dto.status == DocumentStatus.PENDING
    assert [p.page_number for p in dto.pages] == [1]
    assert Path(dto.file_path).read_bytes() == png_bytes
    assert task_queue.enqueued == [(dto.id, 1, dto.file_path)]
    assert repository.get_by_id(dto.id) is not None


def test_pdf_upload_creates_one_page_per_pdf_page_in_order(
    repository, storage, task_queue, pdf_bytes
):
    dto = asyncio.run(_use_case(repository, storage, task_queue).execute("kitap.pdf", pdf_bytes))

    assert dto.total_pages == 3
    assert [page for _, page, _ in task_queue.enqueued] == [1, 2, 3]
    assert (Path(dto.file_path).parent / "pages").is_dir()


def test_unreadable_pdf_falls_back_to_one_page(repository, storage, task_queue):
    """Mevcut davranış: bozuk PDF hata vermez, tek sayfalık doküman olarak kuyruğa girer."""
    dto = asyncio.run(
        _use_case(repository, storage, task_queue).execute("bozuk.pdf", b"not a pdf")
    )
    assert dto.total_pages == 1
    assert len(task_queue.enqueued) == 1


def test_the_document_remembers_the_engine_it_is_read_with(
    repository, storage, task_queue, ocr_engine, png_bytes
):
    use_case = _use_case(repository, storage, task_queue)
    use_case.engines = ocr_engine
    assert asyncio.run(use_case.execute("a.png", png_bytes, engine="accurate")).engine == "accurate"
    dto = asyncio.run(use_case.execute("b.png", png_bytes))
    assert repository.get_by_id(dto.id).engine == "fast"  # the last choice


def test_only_selected_pages_are_kept_with_their_own_numbers(
    repository, storage, task_queue, pdf_bytes
):
    dto = asyncio.run(
        _use_case(repository, storage, task_queue).execute("kitap.pdf", pdf_bytes, "3,1")
    )

    assert dto.total_pages == 2
    assert [p.page_number for p in repository.get_by_id(dto.id).pages] == [1, 3]
    assert [page for _, page, _ in task_queue.enqueued] == [1, 3]


def test_invalid_selection_stores_nothing(repository, storage, task_queue, pdf_bytes):
    with pytest.raises(InvalidPageSelectionException):
        asyncio.run(
            _use_case(repository, storage, task_queue).execute("kitap.pdf", pdf_bytes, "2-4")
        )
    assert repository.list_all() == []
    assert task_queue.enqueued == []
    assert list(storage.base_dir.iterdir()) == []
