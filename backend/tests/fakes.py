"""Domain arayüzlerinin bellek içi (fake) implementasyonları.

Fake'ler gerçek adaptörlerin gözlemlenebilir davranışını taklit eder:
`InMemoryDocumentRepository` her okumada yeni bir kopya döner; böylece use case'in
kaydetmeden yaptığı değişiklikler, SQLite'ta olduğu gibi, kalıcı hale gelmez.
"""

import copy
from typing import Awaitable, Callable, Dict, List, Optional, Sequence, Tuple

from domain.entities.document import Document
from domain.entities.page import Page
from domain.interfaces import (
    IDocumentRepository,
    ILogger,
    INotificationService,
    IOCREngines,
    ITaskQueue,
)
from domain.value_objects.document_edits import DocumentEdits
from domain.value_objects.document_status import DocumentStatus
from domain.value_objects.ocr_capabilities import OcrCapabilities
from domain.value_objects.ocr_engine_choice import OcrEngineOption, OcrEngineOverview
from domain.value_objects.ocr_engine_status import OcrEngineStatus
from domain.value_objects.ocr_result import LayoutData, OCRResult


class InMemoryDocumentRepository(IDocumentRepository):
    def __init__(self) -> None:
        self._documents: Dict[str, Document] = {}
        self._edits: Dict[str, DocumentEdits] = {}
        self.calls: List[str] = []

    def save(self, document: Document) -> None:
        self.calls.append("save")
        self._documents[document.id] = copy.deepcopy(document)

    def get_by_id(self, job_id: str) -> Optional[Document]:
        self.calls.append("get_by_id")
        document = self._documents.get(job_id)
        return copy.deepcopy(document) if document else None

    def list_all(self) -> List[Document]:
        self.calls.append("list_all")
        return [copy.deepcopy(d) for d in self._documents.values()]

    def delete(self, job_id: str) -> None:
        self.calls.append("delete")
        self._documents.pop(job_id, None)
        self._edits.pop(job_id, None)

    def save_page(self, page: Page) -> None:
        self.calls.append("save_page")
        document = self._documents[page.document_id]
        document.pages = [
            copy.deepcopy(page) if p.page_number == page.page_number else p
            for p in document.pages
        ]

    def update_document_progress(
        self, job_id: str, processed_pages: int, status: DocumentStatus
    ) -> None:
        self.calls.append("update_document_progress")
        document = self._documents[job_id]
        document.processed_pages = processed_pages
        document.status = status

    def get_summary(self, job_id: str) -> Optional[Document]:
        self.calls.append("get_summary")
        document = self._documents.get(job_id)
        if not document:
            return None
        summary = copy.copy(document)
        summary.pages = []
        return copy.deepcopy(summary)

    def get_page(self, job_id: str, page_number: int) -> Optional[Page]:
        self.calls.append("get_page")
        document = self._documents.get(job_id)
        if not document:
            return None
        page = next((p for p in document.pages if p.page_number == page_number), None)
        return copy.deepcopy(page) if page else None

    def count_completed_pages(self, job_id: str) -> int:
        self.calls.append("count_completed_pages")
        document = self._documents.get(job_id)
        if not document:
            return 0
        return sum(1 for p in document.pages if p.status == DocumentStatus.COMPLETED)

    def count_finished_pages(self, job_id: str) -> Tuple[int, int]:
        self.calls.append("count_finished_pages")
        document = self._documents.get(job_id)
        if not document:
            return 0, 0
        statuses = [p.status for p in document.pages]
        return statuses.count(DocumentStatus.COMPLETED), statuses.count(DocumentStatus.FAILED)

    def list_unfinished_pages(self) -> List[Tuple[Page, str]]:
        self.calls.append("list_unfinished_pages")
        unfinished = (DocumentStatus.PENDING, DocumentStatus.PROCESSING)
        return [
            (copy.deepcopy(page), document.file_path)
            for document in self._documents.values()  # ekleme sırası = oluşturulma sırası
            for page in sorted(document.pages, key=lambda p: p.page_number)
            if page.status in unfinished
        ]

    def get_edits(self, job_id: str) -> DocumentEdits:
        self.calls.append("get_edits")
        return copy.deepcopy(self._edits.get(job_id, DocumentEdits()))

    def save_edits(self, job_id: str, edits: DocumentEdits) -> None:
        self.calls.append("save_edits")
        self._edits[job_id] = copy.deepcopy(edits)

    # Test yardımcıları -------------------------------------------------

    def set_status(self, job_id: str, status: DocumentStatus) -> None:
        self._documents[job_id].status = status


class FakeTaskQueue(ITaskQueue):
    def __init__(self) -> None:
        self.enqueued: List[Tuple[str, int, str]] = []
        self.cancelled: List[str] = []
        self.started = False

    async def enqueue_page(self, job_id: str, page_number: int, file_path: str) -> None:
        self.enqueued.append((job_id, page_number, file_path))

    async def cancel_job(self, job_id: str) -> None:
        self.cancelled.append(job_id)

    async def start(self) -> None:
        self.started = True

    async def stop(self) -> None:
        self.started = False


class FakeNotificationService(INotificationService):
    def __init__(self) -> None:
        self.messages: List[Tuple[str, dict]] = []

    async def broadcast(self, job_id: str, data: dict) -> None:
        self.messages.append((job_id, data))

    def events(self) -> List[str]:
        return [data["event"] for _, data in self.messages]


class FakeLogger(ILogger):
    def __init__(self) -> None:
        self.messages: List[Tuple[str, str]] = []

    async def log(self, message: str, source: str = "backend") -> None:
        self.messages.append((source, message))


class FakeOCREngine(IOCREngines):
    """Sabit bir sonuç döner; `before_return` ile OCR sırasında olan şeyler taklit edilir."""

    def __init__(
        self,
        text: str = "Merhaba dünya",
        confidence: float = 0.95,
        layout: Optional[LayoutData] = None,
        error: Optional[Exception] = None,
        before_return: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> None:
        self.text = text
        self.confidence = confidence
        self.layout = layout or LayoutData(
            width=100,
            height=200,
            blocks=[{"label": "Text", "bbox": [0, 0, 100, 50], "position": 1}],
            lines=[{"text": text, "bbox": [0, 0, 100, 20], "confidence": confidence}],
        )
        self.error = error
        self.before_return = before_return
        self.calls: List[str] = []
        #: The engine each page was read with.
        self.engines: List[Optional[str]] = []

    async def process_page(
        self, image_path: str, engine: Optional[str] = None
    ) -> Tuple[str, OCRResult, LayoutData]:
        self.calls.append(image_path)
        self.engines.append(engine)
        if self.before_return:
            await self.before_return(image_path)
        if self.error:
            raise self.error
        result = OCRResult(text=self.text, confidence=self.confidence, processing_time=0.0)
        return image_path, result, self.layout

    async def capabilities(self) -> OcrCapabilities:
        return OcrCapabilities(engine="fake", engine_version=None, max_batch=1, device="cpu")

    def status(self) -> OcrEngineStatus:
        return OcrEngineStatus("ready", "cpu")

    def overview(self) -> OcrEngineOverview:
        return OcrEngineOverview((OcrEngineOption("fast", "installed", 5, True, True),), "fast")

    async def install(self, engines: Sequence[str]) -> None:
        pass

    async def remove(self, engine: str) -> None:
        pass

    def select(self, engine: Optional[str]) -> Optional[str]:
        return engine or "fast"
