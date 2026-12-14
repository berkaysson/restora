import dataclasses

import pytest

from domain.entities.document import Document
from domain.entities.page import Page
from domain.value_objects.document_status import DocumentStatus
from domain.value_objects.external_log import ExternalLog
from domain.value_objects.ocr_result import LayoutData, OCRResult, average_line_confidence


def _ocr() -> OCRResult:
    return OCRResult(text="metin", confidence=0.9, processing_time=1.5)


def _layout() -> LayoutData:
    return LayoutData(width=10, height=20)


class TestPage:
    def test_new_page_is_pending(self):
        page = Page(document_id="doc", page_number=1)
        assert page.status == DocumentStatus.PENDING
        assert page.ocr_result is None and page.layout_data is None

    def test_mark_as_processing(self):
        page = Page(document_id="doc", page_number=1)
        page.mark_as_processing()
        assert page.status == DocumentStatus.PROCESSING

    def test_mark_as_completed_sets_results_and_clears_error(self):
        page = Page(document_id="doc", page_number=1, error_message="eski hata")
        page.mark_as_completed("uploads/doc/pages/page_001.png", _ocr(), _layout())
        assert page.status == DocumentStatus.COMPLETED
        assert page.image_path == "uploads/doc/pages/page_001.png"
        assert page.ocr_result == _ocr()
        assert page.layout_data == _layout()
        assert page.error_message is None

    def test_mark_as_failed_keeps_message(self):
        page = Page(document_id="doc", page_number=1)
        page.mark_as_failed("OCR çöktü")
        assert page.status == DocumentStatus.FAILED
        assert page.error_message == "OCR çöktü"


class TestDocument:
    def _document(self, **kwargs) -> Document:
        defaults = dict(id="doc", filename="kitap.pdf", total_pages=2, file_path="/x/kitap.pdf")
        defaults.update(kwargs)
        return Document(**defaults)

    def test_defaults(self):
        document = self._document()
        assert document.status == DocumentStatus.PENDING
        assert document.processed_pages == 0
        assert document.pages == []

    @pytest.mark.parametrize(
        "method, expected",
        [
            ("mark_as_processing", DocumentStatus.PROCESSING),
            ("mark_as_completed", DocumentStatus.COMPLETED),
            ("mark_as_failed", DocumentStatus.FAILED),
        ],
    )
    def test_status_transitions_touch_updated_at(self, method, expected):
        document = self._document()
        before = document.updated_at
        getattr(document, method)()
        assert document.status == expected
        assert document.updated_at >= before

    def test_is_fully_processed_requires_all_pages_and_completed_status(self):
        document = self._document(processed_pages=2)
        assert not document.is_fully_processed()
        document.mark_as_completed()
        assert document.is_fully_processed()

    def test_is_not_fully_processed_with_missing_pages(self):
        document = self._document(processed_pages=1)
        document.mark_as_completed()
        assert not document.is_fully_processed()


class TestValueObjects:
    def test_ocr_result_is_immutable(self):
        with pytest.raises(dataclasses.FrozenInstanceError):
            _ocr().text = "değişti"

    def test_layout_data_is_immutable(self):
        with pytest.raises(dataclasses.FrozenInstanceError):
            _layout().width = 99

    def test_status_values_match_database_strings(self):
        assert [s.value for s in DocumentStatus] == [
            "pending",
            "processing",
            "completed",
            "failed",
            "cancelled",
        ]


class TestExternalLog:
    def test_valid_log(self):
        log = ExternalLog(message="merhaba", source="frontend")
        assert log.source == "frontend"

    @pytest.mark.parametrize("message", ["", "   "])
    def test_rejects_empty_message(self, message):
        with pytest.raises(ValueError):
            ExternalLog(message=message)

    def test_rejects_unknown_source(self):
        with pytest.raises(ValueError):
            ExternalLog(message="merhaba", source="unknown")


# average_line_confidence (E9) -------------------------------------------


def test_page_confidence_is_mean_of_line_confidences():
    lines = [{"confidence": 0.9}, {"confidence": 0.6}, {"confidence": 0.75}]
    assert average_line_confidence(lines) == pytest.approx(0.75)


def test_page_confidence_is_zero_without_lines():
    assert average_line_confidence([]) == 0.0


def test_page_confidence_skips_lines_without_numeric_confidence():
    lines = [{"confidence": 0.8}, {"confidence": None}, {}, {"confidence": True}, {"confidence": 0.4}]
    assert average_line_confidence(lines) == pytest.approx(0.6)


def test_page_confidence_is_zero_when_no_line_has_confidence():
    assert average_line_confidence([{"text": "a"}, {"confidence": None}]) == 0.0
