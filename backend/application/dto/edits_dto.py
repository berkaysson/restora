from typing import Dict, List

from pydantic import BaseModel, Field

from domain.value_objects.document_edits import DocumentEdits, PageEdits


class PageEditsDTO(BaseModel):
    """Edits of one page; lines are indexes into the page's original OCR lines."""

    lines: Dict[int, str] = Field(default_factory=dict)
    deleted_lines: List[int] = Field(default_factory=list)
    hidden_labels: List[str] = Field(default_factory=list)


class DocumentEditsDTO(BaseModel):
    """All edits of a document; pages are keyed by page number."""

    hidden_labels: List[str] = Field(default_factory=list)
    pages: Dict[int, PageEditsDTO] = Field(default_factory=dict)

    def to_domain(self) -> DocumentEdits:
        """Raises ValueError for impossible page numbers or line indexes."""
        return DocumentEdits(
            hidden_labels=tuple(self.hidden_labels),
            pages={
                number: PageEdits(
                    lines=dict(page.lines),
                    deleted_lines=tuple(page.deleted_lines),
                    hidden_labels=tuple(page.hidden_labels),
                )
                for number, page in self.pages.items()
            },
        )

    @classmethod
    def from_domain(cls, edits: DocumentEdits) -> "DocumentEditsDTO":
        return cls(
            hidden_labels=list(edits.hidden_labels),
            pages={
                number: PageEditsDTO(
                    lines=page.lines,
                    deleted_lines=list(page.deleted_lines),
                    hidden_labels=list(page.hidden_labels),
                )
                for number, page in edits.pages.items()
            },
        )
