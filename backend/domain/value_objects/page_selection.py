import re
from dataclasses import dataclass
from typing import Tuple

from domain.exceptions.business_exceptions import InvalidPageSelectionException

#: One entry: a page ("7"), a range ("1-5") or everything from a page on ("10-*").
_ENTRY = re.compile(r"([0-9]{1,9})(?:\s*-\s*([0-9]{1,9}|\*))?")


@dataclass(frozen=True)
class PageSelection:
    """The pages of a document to work with, by their number in the source file."""

    #: Ascending, without duplicates.
    pages: Tuple[int, ...]

    @classmethod
    def all(cls, page_count: int) -> "PageSelection":
        return cls(tuple(range(1, page_count + 1)))

    @classmethod
    def parse(cls, text: str, page_count: int) -> "PageSelection":
        """Read a selection such as ``1-5,7,10-*``; ``*`` is the last page.

        Raises:
            InvalidPageSelectionException: An entry cannot be read, runs
                backwards or names a page the document does not have.
        """
        pages = set()
        for entry in (part.strip() for part in text.split(",")):
            match = _ENTRY.fullmatch(entry)
            if not match:
                raise InvalidPageSelectionException(f"'{entry}' is not a page or a page range.")
            first = int(match[1])
            last = page_count if match[2] == "*" else int(match[2] or first)
            # Checked before the range is expanded: "1-999999999" must stay cheap.
            if first < 1 or max(first, last) > page_count:
                raise InvalidPageSelectionException(
                    f"'{entry}' is outside the document, which has {page_count} page(s)."
                )
            if first > last:
                raise InvalidPageSelectionException(f"'{entry}' runs backwards.")
            pages.update(range(first, last + 1))
        return cls(tuple(sorted(pages)))
