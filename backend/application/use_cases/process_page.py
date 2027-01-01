import asyncio
import os
import time
import shutil
from dataclasses import replace
from typing import Optional
from domain.interfaces import (
    IDocumentRepository,
    IFileStorage,
    ILogger,
    INotificationService,
    IOCREngine,
    IPageRasterizer,
)
from domain.value_objects.document_status import DocumentStatus


class ProcessPageUseCase:
    """
    Tek bir sayfayı OCR ile işlemekten sorumlu Use Case.
    Kuyruktan gelen her sayfa için bu Use Case çalışır.
    Eski queue_manager.py içindeki process_page() metodunun Clean Architecture versiyonu.

    Performans Notu:
        Eski `repository.save(document)` çağrısı tüm sayfaları yeniden yazarak
        N+1 sorguya yol açıyordu. Bu Use Case artık yalnızca hedefli metodlar kullanır
        ve hiçbir çağrı dokümanın diğer sayfalarını okumaz:
          - repository.get_summary()                → doküman satırı (sayfasız)
          - repository.get_page()                   → sadece bu sayfa
          - repository.save_page(page)              → sadece bu sayfa
          - repository.count_finished_pages()       → tek COUNT sorgusu (tamamlanan + hatalı)
          - repository.update_document_progress()   → sadece sayaç
        Sayfa başına maliyet doküman boyutundan bağımsızdır (eskiden get_by_id ile
        her sayfada tüm sayfaların layout JSON'u 3 kez okunuyordu).

    Dosya yapısı (eski storage_manager.py ile uyumlu):
        uploads/{job_id}/pages/page_001.png          ← kalıcı sayfa resmi
        uploads/{job_id}/pages/page_001_ocr.json     ← OCR sonucu
    """

    def __init__(
        self,
        repository: IDocumentRepository,
        storage: IFileStorage,
        ocr_engine: IOCREngine,
        notification_service: Optional[INotificationService] = None,
        *,
        rasterizer: IPageRasterizer,
        logger: ILogger,
    ):
        self.repository = repository
        self.storage = storage
        self.ocr_engine = ocr_engine
        self.notification_service = notification_service
        self.rasterizer = rasterizer
        self.logger = logger

    async def execute(self, job_id: str, page_number: int, file_path: str) -> None:
        """
        Args:
            job_id: Doküman ID'si.
            page_number: İşlenecek sayfa numarası (1-indexed).
            file_path: Asıl PDF veya resim dosyasının yolu.
        """
        start_time = time.time()

        # Document özetini çek (sayfalar olmadan; maliyet doküman boyutundan bağımsız)
        document = self.repository.get_summary(job_id)
        if not document:
            await self.logger.log(f"ProcessPage Error: Document {job_id} not found", "backend")
            return

        # İlgili sayfa entity'sini çek
        page = self.repository.get_page(job_id, page_number)
        if not page:
            await self.logger.log(
                f"ProcessPage Error: Page {page_number} not found in document {job_id}", "backend"
            )
            return

        try:
            await self.logger.log(
                f"ProcessPage: Starting page {page_number} of job {job_id} "
                f"({document.total_pages} pages)",
                "backend"
            )

            # 1. Sayfayı işlemde olarak işaretle — sadece bu sayfa güncellenir (1 sorgu)
            page.mark_as_processing()
            self.repository.save_page(page)

            # WebSocket Bildirimi: Başladı
            if self.notification_service:
                await self.notification_service.broadcast(job_id, {
                    "event": "page_started",
                    "page_number": page_number,
                    "total_pages": document.total_pages
                })

            # 2. Sayfa resmini kalıcı konumuna (pages/page_001.png) kaydet
            final_image_path = self.storage.get_page_image_path(job_id, page_number)
            ext = os.path.splitext(file_path)[1].lower()
            if ext == ".pdf":
                page_image_path = await self.rasterizer.rasterize_page(
                    file_path, page_number, final_image_path
                )
            else:
                # Yüklenen resim pages/ altında değildir; arayüz ve OCR aynı kopyayı kullanır
                if not await asyncio.to_thread(
                    self.storage.ensure_page_image, job_id, page_number, file_path
                ):
                    raise FileNotFoundError(f"Kaynak dosya bulunamadı: {file_path}")
                page_image_path = final_image_path

            # 3. OCR Motorunu çağır
            processed_image_path, ocr_result, layout_data = await self.ocr_engine.process_page(
                page_image_path, document.engine
            )

            # Check if document was deleted or cancelled during OCR processing
            current_doc = self.repository.get_summary(job_id)
            if not current_doc or current_doc.status == DocumentStatus.CANCELLED:
                await self.logger.log(
                    f"ProcessPage: Document {job_id} was deleted or cancelled during OCR. Aborting save.",
                    "backend"
                )
                return

            # 4. OCR Motoru yeni (işlenmiş/temizlenmiş) bir resim döndürdüyse onu kalıcı konuma taşı
            if processed_image_path and processed_image_path != page_image_path:
                if os.path.exists(processed_image_path):
                    shutil.copy2(processed_image_path, page_image_path)
                    try: os.remove(processed_image_path)
                    except: pass

            # 5. Sonuçları JSON olarak kaydet (pages/page_001_ocr.json)
            processing_time = time.time() - start_time
            # Motor süreyi bilmez; rasterize + OCR dahil ölçülen süre sonuca yazılır
            ocr_result = replace(ocr_result, processing_time=processing_time)
            result_data = {
                "job_id": job_id,
                "page_number": page_number,
                "text": ocr_result.text,
                "confidence": ocr_result.confidence,
                "processing_time": processing_time,
                "layout": {
                    "width": layout_data.width,
                    "height": layout_data.height,
                    "blocks": layout_data.blocks,
                    "lines": layout_data.lines,
                },
            }
            # OCR JSON'unu pages/ alt klasörüne kaydet (eski yapı ile uyumlu)
            self.storage.save_json(job_id, f"pages/page_{page_number:03d}_ocr.json", result_data)

            # 6. Sayfa Entity'sini güncelle
            # DB'de mutlak yol değil, frontend'in kullanabileceği relative URL yolu sakla
            # Frontend: ${BASE_URL}/${image_path} → http://localhost:8000/uploads/job/pages/page_001.png
            page.mark_as_completed(page.stored_image_path, ocr_result, layout_data)
            self.repository.save_page(page)

            await self._update_document_progress(job_id, {
                "event": "page_completed",
                "page_number": page_number,
            })

            await self.logger.log(
                f"ProcessPage: Page {page_number} completed in {processing_time:.2f}s", "backend"
            )

        except Exception as e:
            await self.logger.log(
                f"ProcessPage Error: Page {page_number} of job {job_id} failed: {e}", "backend"
            )
            # Doküman OCR sırasında silindiyse yazacak yer yok
            if not self.repository.get_summary(job_id):
                return

            page.mark_as_failed(str(e))
            # Hata durumunda da sadece bu sayfayı güncelle (1 sorgu)
            self.repository.save_page(page)

            # Hatalı sayfa da "bitmiş" sayılır; son sayfaysa doküman burada kapanır
            await self._update_document_progress(job_id, {
                "event": "page_failed",
                "page_number": page_number,
                "error": str(e),
            })

    async def _update_document_progress(self, job_id: str, event: dict) -> None:
        """Doküman sayaçlarını günceller ve olayı ilerleme bilgisiyle yayınlar.

        Tüm sayfalar bittiğinde (başarılı ya da hatalı) doküman da biter: hiç
        hatalı sayfa yoksa COMPLETED, en az biri hatalıysa FAILED. FAILED bir
        doküman yeniden açıldığında yalnızca eksik/hatalı sayfalar tekrar işlenir.
        """
        # Güncel doküman durumu (eşzamanlı worker'larla kayıp güncellemeyi önler)
        fresh_doc = self.repository.get_summary(job_id)
        if not fresh_doc:
            return

        completed_count, failed_count = self.repository.count_finished_pages(job_id)

        if completed_count + failed_count >= fresh_doc.total_pages:
            if failed_count:
                new_status = DocumentStatus.FAILED
                await self.logger.log(
                    f"ProcessPage: Job {job_id} finished with {failed_count} failed page(s).",
                    "backend",
                )
            else:
                new_status = DocumentStatus.COMPLETED
                await self.logger.log(f"ProcessPage: Job {job_id} fully completed!", "backend")
        else:
            new_status = fresh_doc.status

        self.repository.update_document_progress(job_id, completed_count, new_status)

        if self.notification_service:
            await self.notification_service.broadcast(job_id, {
                **event,
                "processed_pages": completed_count,
                "failed_pages": failed_count,
                "total_pages": fresh_doc.total_pages,
                "status": new_status.value,
            })
