from application.dto.edits_dto import DocumentEditsDTO
from domain.exceptions.business_exceptions import DocumentNotFoundException
from domain.interfaces import IDocumentRepository


class GetDocumentEditsUseCase:
    """Returns the user's saved edits of a document; empty if there are none."""

    def __init__(self, repository: IDocumentRepository):
        self.repository = repository

    async def execute(self, job_id: str) -> DocumentEditsDTO:
        """Raises DocumentNotFoundException if the document does not exist."""
        if not self.repository.get_summary(job_id):
            raise DocumentNotFoundException(job_id)
        return DocumentEditsDTO.from_domain(self.repository.get_edits(job_id))
