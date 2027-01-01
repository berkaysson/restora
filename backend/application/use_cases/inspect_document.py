import asyncio

from application.dto.document_dto import DocumentInfoDTO
from application.use_cases.upload_document import supported_extension
from domain.exceptions.business_exceptions import UnreadableDocumentException
from domain.interfaces import IPageRasterizer


class InspectDocumentUseCase:
    """Tells what a file holds before it is uploaded; nothing is stored."""

    def __init__(self, *, rasterizer: IPageRasterizer):
        self.rasterizer = rasterizer

    async def execute(self, filename: str, content: bytes) -> DocumentInfoDTO:
        """
        Raises:
            ValueError: The file type is not supported.
            UnreadableDocumentException: The PDF is damaged or password-protected.
        """
        if supported_extension(filename) != ".pdf":
            return DocumentInfoDTO(page_count=1)
        try:
            # In a thread: it may wait for a page that is being rasterized.
            page_count = await asyncio.to_thread(self.rasterizer.count_pages, content)
        except Exception as e:
            raise UnreadableDocumentException(f"{filename} could not be read: {e}") from e
        return DocumentInfoDTO(page_count=page_count)
