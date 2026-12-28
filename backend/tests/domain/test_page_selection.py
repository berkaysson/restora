import pytest

from domain.exceptions.business_exceptions import InvalidPageSelectionException
from domain.value_objects.page_selection import PageSelection


@pytest.mark.parametrize(
    "text, pages",
    [
        ("1-5,7,10-*", (1, 2, 3, 4, 5, 7, 10, 11, 12)),
        ("7", (7,)),
        (" 1 - 2 , 4 ", (1, 2, 4)),
        ("12-*", (12,)),
        ("8,1-3,2-4,8", (1, 2, 3, 4, 8)),
    ],
)
def test_reads_pages_and_ranges(text, pages):
    assert PageSelection.parse(text, page_count=12).pages == pages


@pytest.mark.parametrize(
    "text",
    ["", "1,,3", "1,", "a", "-3", "*", "*-3", "1-2-3", "1;3", "²", "0", "13", "5-13", "13-*",
     "5-2", "1-999999999"],
)
def test_rejects_what_it_cannot_apply(text):
    with pytest.raises(InvalidPageSelectionException):
        PageSelection.parse(text, page_count=12)


def test_all_pages():
    assert PageSelection.all(3).pages == (1, 2, 3)
