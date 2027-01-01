import asyncio
import os
from typing import Optional
from domain.entities.document import Document
from domain.interfaces import IDocumentRepository, IFileStorage, ILogger
from domain.value_objects.document_status import DocumentStatus
from application.dto.document_dto import DocumentDTO

class GetDocumentUseCase:
    """Belirli bir dokümanın detaylarını getirir."""

    def __init__(self, repository: IDocumentRepository, storage: IFileStorage, *, logger: ILogger):
        self.repository = repository
        self.storage = storage
        self.logger = logger

    async def execute(self, job_id: str) -> Optional[DocumentDTO]:
        document = self.repository.get_by_id(job_id)
        if not document:
            return None

        await self._restore_uploaded_image(document)
        return DocumentDTO.from_document(document)

    async def _restore_uploaded_image(self, document: Document) -> None:
        """Eski sürümlerin pages/ altına kaydetmediği sayfa resmini oluşturur.

        Tamamlanmış dokümanlar yeniden işlenmeden açıldığı için burada yapılır.
        Başarısız olursa doküman yine de açılır.
        """
        if os.path.splitext(document.file_path)[1].lower() == ".pdf":
            return
        for page in document.pages:
            if page.status != DocumentStatus.COMPLETED:
                continue
            try:
                has_image = await asyncio.to_thread(
                    self.storage.ensure_page_image,
                    document.id, page.page_number, document.file_path,
                )
            except Exception as e:
                await self.logger.log(
                    f"GetDocument: Page image of job {document.id} could not be restored: {e}",
                    "backend",
                )
                continue
            if has_image and page.image_path != page.stored_image_path:
                page.image_path = page.stored_image_path
                self.repository.save_page(page)
