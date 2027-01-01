from dataclasses import dataclass, field
from typing import Dict, Tuple


@dataclass(frozen=True)
class PageEdits:
    """What the user changed on one page.

    Lines are identified by their index in the page's original OCR lines, so the
    OCR result itself stays untouched and every edit can be undone.
    """

    #: Line index → corrected text.
    lines: Dict[int, str] = field(default_factory=dict)
    deleted_lines: Tuple[int, ...] = ()
    #: Layout labels hidden on this page.
    hidden_labels: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if any(index < 0 for index in (*self.lines, *self.deleted_lines)):
            raise ValueError("Line indexes cannot be negative")


@dataclass(frozen=True)
class DocumentEdits:
    """Everything the user changed in a document, kept apart from the OCR result."""

    #: Layout labels hidden in the whole document.
    hidden_labels: Tuple[str, ...] = ()
    #: Page number (from 1) → edits; pages without edits are left out.
    pages: Dict[int, PageEdits] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if any(number < 1 for number in self.pages):
            raise ValueError("Page numbers start at 1")
