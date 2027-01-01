import uuid
import os
from typing import Optional
from domain.entities.document import Document
from domain.entities.page import Page
from domain.interfaces import (
    IDocumentRepository,
    IFileStorage,
    IOCREngines,
    IPageRasterizer,
    ITaskQueue,
)
from domain.value_objects.page_selection import PageSelection
from application.dto.document_dto import DocumentDTO

def supported_extension(filename: str) -> str:
    """Dosyanın uzantısını döner; desteklenmiyorsa ValueError fırlatır."""
    allowed_extensions = [".pdf", ".png", ".jpg", ".jpeg"]
    ext = os.path.splitext(filename)[1].lower()
    if ext not in allowed_extensions:
        raise ValueError(
            f"Desteklenmeyen dosya formatı: {ext}. Sadece PDF ve resim dosyaları kabul edilir."
        )
    return ext


class UploadDocumentUseCase:
    """Yeni bir doküman yükleme iş akışını yönetir."""

    def __init__(
        self,
        repository: IDocumentRepository,
        storage: IFileStorage,
        task_queue: ITaskQueue,
        *,
        rasterizer: IPageRasterizer,
        engines: Optional[IOCREngines] = None,
    ):
        self.repository = repository
        self.storage = storage
        self.task_queue = task_queue
        self.rasterizer = rasterizer
        self.engines = engines

    async def execute(
        self,
        filename: str,
        content: bytes,
        pages: Optional[str] = None,
        engine: Optional[str] = None,
    ) -> DocumentDTO:
        """
        Args:
            pages: İşlenecek sayfalar, örn. "1-5,7,10-*"; None ise tüm sayfalar.
                Sayfalar kaynak dosyadaki numaralarını korur; total_pages
                yalnızca seçilen sayfaları sayar.
            engine: Okuyacak OCR motoru; None ise son seçilen.

        Raises:
            ValueError: Dosya tipi desteklenmiyorsa.
            InvalidPageSelectionException: Sayfa seçimi geçersizse.
        """
        # 1. Dosya tipi kontrolü
        ext = supported_extension(filename)

        # 2. İşlenecek sayfaları belirle; seçim geçersizse hiçbir şey kaydedilmez
        page_count = self._get_page_count(ext, content)
        if pages is None:
            selection = PageSelection.all(page_count)
        else:
            selection = PageSelection.parse(pages, page_count)

        # 3. Benzersiz bir Job ID oluştur
        job_id = str(uuid.uuid4())

        # 4. Dosyayı Infrastructure üzerinden kaydet
        file_path = self.storage.save_file(job_id, filename, content)

        # 5. Domain Entity'lerini oluştur (Doküman + Sayfalar)
        document = Document(
            id=job_id,
            filename=filename,
            total_pages=len(selection.pages),
            file_path=file_path,
            engine=self.engines.select(engine) if self.engines else engine,
        )
        for i in selection.pages:
            document.pages.append(Page(document_id=job_id, page_number=i))

        # 6. Veritabanına kaydet
        self.repository.save(document)

        # 7. Her sayfayı kuyruğa ekle (asenkron işleme başlatılır)
        for i in selection.pages:
            await self.task_queue.enqueue_page(job_id, i, file_path)

        return DocumentDTO.from_document(document)

    def _get_page_count(self, ext: str, content: bytes) -> int:
        """Dosyanın sayfa sayısını belirler (PDF için gerçek sayı, resim için 1)."""
        if ext == ".pdf":
            try:
                return self.rasterizer.count_pages(content)
            except Exception:
                return 1
        return 1  # Resim dosyaları tek sayfadır
