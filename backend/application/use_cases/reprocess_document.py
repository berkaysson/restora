import asyncio
import os
import json
from domain.interfaces import IDocumentRepository, IFileStorage, ILogger, ITaskQueue
from domain.value_objects.document_status import DocumentStatus
from domain.value_objects.ocr_result import OCRResult, LayoutData, average_line_confidence
from domain.exceptions.business_exceptions import DocumentNotFoundException
from application.dto.document_dto import DocumentDTO


class ReprocessDocumentUseCase:
    """
    Mevcut bir dokümanı yeniden işleme iş akışını yönetir.

    Akış:
      1. Dokümanı Repository'den çek (bulunamazsa hata fırlat).
      2. Her sayfa için diskte yeni formatta OCR JSON dosyası var mı kontrol et:
         - Varsa → JSON'u okuyup DB'yi anında güncelle (Hızlı Yol, OCR çalışmaz).
         - Yoksa → Sayfayı ITaskQueue'ya ekle (OCR kuyruğu).
      3. Güncellenmiş entity'i kaydet.
      4. Sadece eksik sayfaları kuyruğa ekle.
    """

    def __init__(
        self,
        repository: IDocumentRepository,
        storage: IFileStorage,
        task_queue: ITaskQueue,
        *,
        logger: ILogger,
    ):
        self.repository = repository
        self.storage = storage
        self.task_queue = task_queue
        self.logger = logger

    async def execute(self, job_id: str) -> DocumentDTO:
        """
        Args:
            job_id: Yeniden işlenecek dokümanın ID'si.

        Returns:
            Güncellenen dokümanın DTO'su.

        Raises:
            DocumentNotFoundException: Doküman bulunamazsa.
            FileNotFoundError: Fiziksel dosya storage'da yoksa.
        """
        # 1. Dokümanı Repository'den çek
        document = self.repository.get_by_id(job_id)
        if not document:
            raise DocumentNotFoundException(job_id)

        await self.logger.log(
            f"ReprocessDocument: Starting reprocess for job {job_id} "
            f"({document.filename}, {document.total_pages} pages)",
            "backend",
        )

        # 2. Fiziksel dosyanın varlığını kontrol et
        if not os.path.exists(document.file_path):
            raise FileNotFoundError(
                f"Doküman dosyası storage'da bulunamadı: {document.file_path}"
            )

        # Job kök klasörü (file_path'in bulunduğu dizin)
        job_dir = os.path.dirname(document.file_path)

        # 3. Akıllı İşleme: Her sayfa için mevcut OCR JSON'unu kontrol et
        pages_to_enqueue = []
        document.processed_pages = 0  # Sayacı sıfırla, aşağıda yeniden hesaplanacak

        for page in document.pages:
            # Sadece yeni yapıyla uyumlu pages/page_001_ocr.json formatını kontrol et
            ocr_path = os.path.join(job_dir, "pages", f"page_{page.page_number:03d}_ocr.json")

            if os.path.exists(ocr_path):
                try:
                    ocr_result, layout_data = self._load_ocr_json(ocr_path)

                    # Sayfa resmi (pages/page_001.png); yüklenen resimlerde eksikse oluşturulur
                    has_image = await asyncio.to_thread(
                        self.storage.ensure_page_image, job_id, page.page_number, document.file_path
                    )
                    final_img_path = page.stored_image_path if has_image else ""

                    page.mark_as_completed(final_img_path, ocr_result, layout_data)
                    document.processed_pages += 1

                    await self.logger.log(
                        f"Reprocess: Page {page.page_number} recovered from {os.path.basename(ocr_path)}.",
                        "backend",
                    )
                except Exception as e:
                    await self.logger.log(
                        f"Reprocess: Failed to recover page {page.page_number} from JSON: {e}",
                        "backend",
                    )
                    page.status = DocumentStatus.PENDING
                    page.ocr_result = None
                    page.layout_data = None
                    page.image_path = None
                    page.error_message = None
                    pages_to_enqueue.append(page)
            else:
                # OCR dosyası yok — sayfayı sıfırla ve kuyruğa ekle
                page.status = DocumentStatus.PENDING
                page.ocr_result = None
                page.layout_data = None
                page.image_path = None
                page.error_message = None
                pages_to_enqueue.append(page)

        # 4. Doküman durumunu güncelle
        if document.processed_pages >= document.total_pages:
            document.mark_as_completed()
            await self.logger.log(
                f"Reprocess: Job {job_id} fully recovered from existing files. No OCR needed.",
                "backend",
            )
        else:
            document.status = DocumentStatus.PROCESSING
            await self.logger.log(
                f"Reprocess: Job {job_id} — {document.processed_pages} recovered, "
                f"{len(pages_to_enqueue)} pages will be OCR'd.",
                "backend",
            )

        # Kaydet
        self.repository.save(document)

        # 5. Sadece eksik sayfaları kuyruğa ekle
        for page in pages_to_enqueue:
            await self.task_queue.enqueue_page(job_id, page.page_number, document.file_path)

        return DocumentDTO.from_document(document)

    def _load_ocr_json(self, json_path: str):
        """
        OCR JSON dosyasını okuyup (OCRResult, LayoutData) döner.
        Sadece yeni (blocks / lines) key'lerini destekler.
        """
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        layout_raw = data.get("layout", {})
        layout_data = LayoutData(
            width=layout_raw.get("width", 0),
            height=layout_raw.get("height", 0),
            blocks=layout_raw.get("blocks", []),
            lines=layout_raw.get("lines", []),
        )

        # Eski JSON'larda confidence sabit 0.95 yazılı; satırlardan yeniden hesaplanır.
        ocr_result = OCRResult(
            text=data.get("text", ""),
            confidence=average_line_confidence(layout_data.lines),
            processing_time=data.get("processing_time", 0.0),
        )

        return ocr_result, layout_data
