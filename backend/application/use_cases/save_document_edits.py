from application.dto.edits_dto import DocumentEditsDTO
from domain.exceptions.business_exceptions import DocumentNotFoundException
from domain.interfaces import IDocumentRepository


class SaveDocumentEditsUseCase:
    """Replaces the user's saved edits of a document. The OCR result is not touched."""

    def __init__(self, repository: IDocumentRepository):
        self.repository = repository

    async def execute(self, job_id: str, edits: DocumentEditsDTO) -> None:
        """
        Raises:
            DocumentNotFoundException: The document does not exist.
            ValueError: A page number or line index is impossible.
        """
        if not self.repository.get_summary(job_id):
            raise DocumentNotFoundException(job_id)
        # Page numbers are those of the source file, so with only some pages
        # selected they can be higher than total_pages.
        self.repository.save_edits(job_id, edits.to_domain())
