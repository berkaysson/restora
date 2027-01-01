from dataclasses import dataclass, field
from typing import List, Optional
from datetime import datetime, timezone
from domain.value_objects.document_status import DocumentStatus
from domain.entities.page import Page

def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Document:
    """OCR sistemindeki ana dokümanı temsil eden Entity (Aggregate Root)."""
    id: str  # Job ID
    filename: str
    total_pages: int
    file_path: str
    status: DocumentStatus = DocumentStatus.PENDING
    processed_pages: int = 0
    #: OCR engine chosen for it; None: whichever is installed (older documents).
    engine: Optional[str] = None
    pages: List[Page] = field(default_factory=list)
    created_at: datetime = field(default_factory=_now)
    updated_at: datetime = field(default_factory=_now)

    def mark_as_processing(self) -> None:
        self.status = DocumentStatus.PROCESSING
        self.updated_at = _now()

    def mark_as_completed(self) -> None:
        self.status = DocumentStatus.COMPLETED
        self.updated_at = _now()

    def mark_as_failed(self) -> None:
        self.status = DocumentStatus.FAILED
        self.updated_at = _now()

    def is_fully_processed(self) -> bool:
        return self.processed_pages == self.total_pages and self.status == DocumentStatus.COMPLETED
