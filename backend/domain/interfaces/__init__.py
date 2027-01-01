from abc import ABC, abstractmethod
from typing import List, Optional, Sequence, Tuple, Union
from domain.entities.document import Document
from domain.entities.page import Page
from domain.value_objects.document_edits import DocumentEdits
from domain.value_objects.document_status import DocumentStatus
from domain.value_objects.ocr_capabilities import OcrCapabilities
from domain.value_objects.ocr_engine_status import OcrEngineStatus
from domain.value_objects.ocr_engine_choice import OcrEngineOverview
from domain.value_objects.ocr_result import OCRResult, LayoutData

class IDocumentRepository(ABC):
    @abstractmethod
    def save(self, document: Document) -> None:
        pass

    @abstractmethod
    def get_by_id(self, job_id: str) -> Optional[Document]:
        pass

    @abstractmethod
    def list_all(self) -> List[Document]:
        pass

    @abstractmethod
    def delete(self, job_id: str) -> None:
        pass

    @abstractmethod
    def save_page(self, page: Page) -> None:
        """Tek bir sayfanın durumunu atomik olarak günceller (N+1 sorguyu önler)."""
        pass

    @abstractmethod
    def update_document_progress(
        self, job_id: str, processed_pages: int, status: DocumentStatus
    ) -> None:
        """Dokümanın processed_pages ve status alanını günceller (1 UPDATE sorgusu)."""
        pass

    @abstractmethod
    def get_summary(self, job_id: str) -> Optional[Document]:
        """Dokümanı sayfaları OLMADAN getirir (pages boş liste).

        Durum, sayfa sayısı ve dosya yolu gereken sıcak yollar için; sayfaların
        layout verisini okumaz, maliyeti doküman boyutundan bağımsızdır.
        """
        pass

    @abstractmethod
    def get_page(self, job_id: str, page_number: int) -> Optional[Page]:
        """Tek bir sayfayı getirir; yoksa None."""
        pass

    @abstractmethod
    def count_completed_pages(self, job_id: str) -> int:
        """Dokümanın COMPLETED durumundaki sayfa sayısını döner."""
        pass

    @abstractmethod
    def count_finished_pages(self, job_id: str) -> Tuple[int, int]:
        """Dokümanın (COMPLETED, FAILED) sayfa sayılarını tek sorguda döner."""
        pass

    @abstractmethod
    def list_unfinished_pages(self) -> List[Tuple[Page, str]]:
        """PENDING veya PROCESSING durumundaki tüm sayfaları (sayfa, kaynak dosya yolu) olarak döner.

        Sıra: dokümanın oluşturulma zamanı, sonra sayfa numarası. Açılışta yarım
        kalan işleri yeniden kuyruğa almak için kullanılır.
        """
        pass

    @abstractmethod
    def get_edits(self, job_id: str) -> DocumentEdits:
        """The user's edits of the document; empty if none were saved."""
        pass

    @abstractmethod
    def save_edits(self, job_id: str, edits: DocumentEdits) -> None:
        """Replaces the user's edits of an existing document."""
        pass

class IFileStorage(ABC):
    @abstractmethod
    def save_file(self, job_id: str, filename: str, content: bytes) -> str:
        pass

    @abstractmethod
    def save_json(self, job_id: str, filename: str, data: dict) -> str:
        pass

    @abstractmethod
    def delete_job_directory(self, job_id: str) -> None:
        pass

    @abstractmethod
    def get_page_image_path(self, job_id: str, page_number: int) -> str:
        """Sayfa resminin kalıcı yolunu döner (örn. uploads/{job_id}/pages/page_001.png)."""
        pass

    @abstractmethod
    def ensure_page_image(self, job_id: str, page_number: int, source_path: str) -> bool:
        """Kalıcı sayfa resmi yoksa yüklenen resim dosyasından oluşturur (bloklayıcı).

        PDF sayfalarını oluşturmaz (bkz. IPageRasterizer). Sonuçta sayfa resmi
        varsa True döner; kaynak resim okunamıyorsa hata fırlatır.
        """
        pass

class IPageRasterizer(ABC):
    """Çok sayfalı belgelerden (PDF) sayfa resmi üretir."""

    @abstractmethod
    def count_pages(self, document: Union[str, bytes]) -> int:
        """Yolu ya da içeriği verilen belgenin sayfa sayısını döner (bloklayıcı)."""
        pass

    @abstractmethod
    async def rasterize_page(self, document_path: str, page_number: int, output_path: str) -> str:
        """Sayfayı (1-indexed) PNG olarak output_path'e yazar ve yolu döner."""
        pass

class IOCREngine(ABC):
    @abstractmethod
    async def process_page(
        self, image_path: str, engine: Optional[str] = None
    ) -> Tuple[str, OCRResult, LayoutData]:
        """Read a page; ``engine`` is the document's choice where there are several."""
        pass

    @abstractmethod
    async def capabilities(self) -> OcrCapabilities:
        """Engine name and version, batch limit, device and languages."""
        pass

    @abstractmethod
    def status(self) -> OcrEngineStatus:
        """Current state and device; never starts the engine."""
        pass


class IOCREngines(IOCREngine):
    """The engines the user can choose between; reads each page with the right one."""

    @abstractmethod
    def overview(self) -> OcrEngineOverview:
        """Every engine, whether it is installed, and the last choice."""
        pass

    @abstractmethod
    async def install(self, engines: Sequence[str]) -> None:
        """Start downloading these engines; returns at once.

        Raises:
            UnknownEngineException, EngineBusyException
        """
        pass

    @abstractmethod
    async def remove(self, engine: str) -> None:
        """Delete an engine and its models.

        Raises:
            UnknownEngineException, EngineBusyException: it is reading a page.
        """
        pass

    @abstractmethod
    def select(self, engine: Optional[str]) -> Optional[str]:
        """The engine for a new document: ``engine`` if it can be used, else the
        last choice. Remembers it. None: no engine is installed."""
        pass


class ITaskQueue(ABC):
    @abstractmethod
    async def enqueue_page(self, job_id: str, page_number: int, file_path: str) -> None:
        """Bir sayfayı işlenmek üzere kuyruğa ekler."""
        pass

    @abstractmethod
    async def cancel_job(self, job_id: str) -> None:
        """Aktif bir işi iptal eder."""
        pass

    @abstractmethod
    async def start(self) -> None:
        """Kuyruk worker'larını başlatır."""
        pass

    @abstractmethod
    async def stop(self) -> None:
        """Kuyruk worker'larını durdurur."""
        pass

class INotificationService(ABC):
    @abstractmethod
    async def broadcast(self, job_id: str, data: dict) -> None:
        """Tüm bağlı istemcilere veya belirli bir job_id grubuna bildirim gönderir."""
        pass


class ILogger(ABC):
    @abstractmethod
    async def log(self, message: str, source: str = "backend") -> None:
        """Broadcast a log message to clients."""
        pass

