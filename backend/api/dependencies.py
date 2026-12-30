import os
from pathlib import Path
from typing import Optional

from fastapi import Depends
from infrastructure.database.sqlite_document_repository import SqliteDocumentRepository
from infrastructure.storage.local_file_storage import LocalFileStorage
from infrastructure.queue.async_processing_queue import AsyncProcessingQueue
from infrastructure.notifications.websocket_notification_service import (
    WebSocketNotificationService,
)
from infrastructure.ocr.worker_ocr_engine import EXE_ENV, WorkerOcrEngine
from infrastructure.ocr.worker_package import (
    URL_ENV,
    WorkerInstaller,
    choose_package,
    installed_gpus,
    read_package_list,
)
from infrastructure.logging.websocket_logger import WebSocketLogger
from infrastructure.pdf.pdfium_rasterizer import PdfiumRasterizer
from application.use_cases.upload_document import UploadDocumentUseCase
from application.use_cases.inspect_document import InspectDocumentUseCase
from application.use_cases.process_page import ProcessPageUseCase
from application.use_cases.reprocess_document import ReprocessDocumentUseCase
from application.use_cases.list_documents import ListDocumentsUseCase
from application.use_cases.get_document import GetDocumentUseCase
from application.use_cases.get_document_edits import GetDocumentEditsUseCase
from application.use_cases.save_document_edits import SaveDocumentEditsUseCase
from application.use_cases.delete_document import DeleteDocumentUseCase
from application.use_cases.cancel_document import CancelDocumentUseCase
from application.use_cases.get_ocr_engine_status import GetOcrEngineStatusUseCase
from application.use_cases.approve_ocr_setup import ApproveOcrSetupUseCase
from application.use_cases.ingest_external_log import IngestExternalLogUseCase
from application.use_cases.recover_unfinished_pages import RecoverUnfinishedPagesUseCase

#: Folder for downloaded programs and models; set by the desktop app only.
LOCAL_DIR_ENV = "RESTORA_LOCAL_DIR"

# Singletons
_repository_instance = None
_storage_instance = None
_task_queue_instance = None
_notification_service_instance = None
_ocr_engine_instance = None
_logger_instance = None
_rasterizer_instance = None

def get_repository() -> SqliteDocumentRepository:
    global _repository_instance
    if _repository_instance is None:
        _repository_instance = SqliteDocumentRepository()
    return _repository_instance


def get_storage() -> LocalFileStorage:
    global _storage_instance
    if _storage_instance is None:
        _storage_instance = LocalFileStorage(base_dir="uploads")
    return _storage_instance


def get_notification_service() -> WebSocketNotificationService:
    global _notification_service_instance
    if _notification_service_instance is None:
        _notification_service_instance = WebSocketNotificationService()
    return _notification_service_instance


def get_ocr_engine() -> WorkerOcrEngine:
    """OCR runs in the Surya worker process; main.py starts and stops it."""
    global _ocr_engine_instance
    if _ocr_engine_instance is None:
        _ocr_engine_instance = WorkerOcrEngine(logger=get_logger(), installer=_worker_installer())
    return _ocr_engine_instance


def _worker_installer() -> Optional[WorkerInstaller]:
    """The desktop app downloads its OCR worker; development runs the one it has."""
    local_dir = os.environ.get(LOCAL_DIR_ENV)
    if not local_dir or os.environ.get(EXE_ENV):
        return None
    url, packages, models = read_package_list()
    package = choose_package(packages, installed_gpus())
    return WorkerInstaller(
        Path(local_dir) / "worker",
        os.environ.get(URL_ENV) or url,
        package,
        models,
        # Set by restora_api.py; the worker downloads the models into it.
        Path(os.environ.get("MODEL_CACHE_DIR") or Path(local_dir) / "models"),
    )


def get_logger() -> WebSocketLogger:
    global _logger_instance
    if _logger_instance is None:
        _logger_instance = WebSocketLogger()
    return _logger_instance


def get_rasterizer() -> PdfiumRasterizer:
    global _rasterizer_instance
    if _rasterizer_instance is None:
        _rasterizer_instance = PdfiumRasterizer(logger=get_logger())
    return _rasterizer_instance


def get_task_queue() -> AsyncProcessingQueue:
    """Takes pages at once; main.py starts working on them when OCR is ready."""
    global _task_queue_instance
    if _task_queue_instance is None:

        async def process_page_callback(job_id: str, page_number: int, file_path: str):
            # Create use case dynamically to avoid circular dependencies during initialization
            use_case = ProcessPageUseCase(
                repository=get_repository(),
                storage=get_storage(),
                ocr_engine=get_ocr_engine(),
                notification_service=get_notification_service(),
                rasterizer=get_rasterizer(),
                logger=get_logger(),
            )
            await use_case.execute(job_id, page_number, file_path)

        _task_queue_instance = AsyncProcessingQueue(page_processor=process_page_callback)
    return _task_queue_instance


# Use Case factory functions
def get_upload_use_case(
    repository: SqliteDocumentRepository = Depends(get_repository),
    storage: LocalFileStorage = Depends(get_storage),
    task_queue: AsyncProcessingQueue = Depends(get_task_queue),
    rasterizer: PdfiumRasterizer = Depends(get_rasterizer),
) -> UploadDocumentUseCase:
    return UploadDocumentUseCase(repository, storage, task_queue, rasterizer=rasterizer)


def get_inspect_document_use_case(
    rasterizer: PdfiumRasterizer = Depends(get_rasterizer),
) -> InspectDocumentUseCase:
    return InspectDocumentUseCase(rasterizer=rasterizer)


def get_process_page_use_case(
    repository: SqliteDocumentRepository = Depends(get_repository),
    storage: LocalFileStorage = Depends(get_storage),
    ocr_engine: WorkerOcrEngine = Depends(get_ocr_engine),
    notification_service: WebSocketNotificationService = Depends(
        get_notification_service
    ),
    rasterizer: PdfiumRasterizer = Depends(get_rasterizer),
    logger: WebSocketLogger = Depends(get_logger),
) -> ProcessPageUseCase:
    return ProcessPageUseCase(
        repository, storage, ocr_engine, notification_service,
        rasterizer=rasterizer, logger=logger,
    )


def get_reprocess_document_use_case(
    repository: SqliteDocumentRepository = Depends(get_repository),
    storage: LocalFileStorage = Depends(get_storage),
    task_queue: AsyncProcessingQueue = Depends(get_task_queue),
    logger: WebSocketLogger = Depends(get_logger),
) -> ReprocessDocumentUseCase:
    return ReprocessDocumentUseCase(repository, storage, task_queue, logger=logger)


def get_list_documents_use_case(
    repository: SqliteDocumentRepository = Depends(get_repository),
) -> ListDocumentsUseCase:
    return ListDocumentsUseCase(repository)


def get_get_document_use_case(
    repository: SqliteDocumentRepository = Depends(get_repository),
) -> GetDocumentUseCase:
    return GetDocumentUseCase(repository)


def get_get_document_edits_use_case(
    repository: SqliteDocumentRepository = Depends(get_repository),
) -> GetDocumentEditsUseCase:
    return GetDocumentEditsUseCase(repository)


def get_save_document_edits_use_case(
    repository: SqliteDocumentRepository = Depends(get_repository),
) -> SaveDocumentEditsUseCase:
    return SaveDocumentEditsUseCase(repository)


def get_delete_document_use_case(
    repository: SqliteDocumentRepository = Depends(get_repository),
    storage: LocalFileStorage = Depends(get_storage),
    task_queue: AsyncProcessingQueue = Depends(get_task_queue),
    logger: WebSocketLogger = Depends(get_logger),
) -> DeleteDocumentUseCase:
    return DeleteDocumentUseCase(repository, storage, task_queue, logger=logger)


def get_cancel_document_use_case(
    repository: SqliteDocumentRepository = Depends(get_repository),
    storage: LocalFileStorage = Depends(get_storage),
    task_queue: AsyncProcessingQueue = Depends(get_task_queue),
    notification_service: WebSocketNotificationService = Depends(
        get_notification_service
    ),
    logger: WebSocketLogger = Depends(get_logger),
) -> CancelDocumentUseCase:
    return CancelDocumentUseCase(
        repository, storage, task_queue, notification_service, logger=logger
    )


def get_recover_unfinished_pages_use_case() -> RecoverUnfinishedPagesUseCase:
    """Açılışta çağrılır (istek bağlamı yok, Depends kullanılmaz)."""
    return RecoverUnfinishedPagesUseCase(
        get_repository(), get_task_queue(), logger=get_logger()
    )


def get_ocr_engine_status_use_case(
    ocr_engine: WorkerOcrEngine = Depends(get_ocr_engine),
) -> GetOcrEngineStatusUseCase:
    return GetOcrEngineStatusUseCase(ocr_engine)


def get_approve_ocr_setup_use_case(
    ocr_engine: WorkerOcrEngine = Depends(get_ocr_engine),
) -> ApproveOcrSetupUseCase:
    return ApproveOcrSetupUseCase(ocr_engine)


def get_ingest_external_log_use_case(
    logger: WebSocketLogger = Depends(get_logger),
) -> IngestExternalLogUseCase:
    return IngestExternalLogUseCase(logger)
