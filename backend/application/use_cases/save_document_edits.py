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
        document = self.repository.get_summary(job_id)
        if not document:
            raise DocumentNotFoundException(job_id)
        domain_edits = edits.to_domain()
        if any(number > document.total_pages for number in domain_edits.pages):
            raise ValueError(f"The document has only {document.total_pages} page(s)")
        self.repository.save_edits(job_id, domain_edits)
