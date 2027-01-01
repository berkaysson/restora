import json
from dataclasses import asdict
from sqlite3 import Row
from datetime import datetime, timezone
from domain.entities.document import Document
from domain.entities.page import Page
from domain.value_objects.document_edits import DocumentEdits, PageEdits
from domain.value_objects.document_status import DocumentStatus
from domain.value_objects.ocr_result import OCRResult, LayoutData

def _utc(timestamp: str) -> datetime:
    """SQLite'ın CURRENT_TIMESTAMP değeri: UTC, ama saat dilimi yazmaz."""
    return datetime.fromisoformat(timestamp).replace(tzinfo=timezone.utc)


class DatabaseMapper:
    """Veritabanı satırları ile Domain Entity'leri arasında dönüşüm sağlar."""

    @staticmethod
    def to_page_entity(row: Row) -> Page:
        ocr_result = None
        if row["ocr_text"] is not None:
            ocr_result = OCRResult(
                text=row["ocr_text"],
                confidence=row["confidence_score"] or 0.0,
                processing_time=row["processing_time"] or 0.0
            )

        layout_data = None
        if row["layout_json"] is not None:
            try:
                data = json.loads(row["layout_json"])
                layout_data = LayoutData(
                    width=data.get("width", 0),
                    height=data.get("height", 0),
                    # Hem yeni (blocks) hem eski (layout_blocks) anahtarını destekle
                    blocks=data.get("blocks", data.get("layout_blocks", [])),
                    # Hem yeni (lines) hem eski (text_lines) anahtarını destekle
                    lines=data.get("lines", data.get("text_lines", []))
                )
            except (json.JSONDecodeError, TypeError):
                pass

        return Page(
            document_id=row["document_id"],
            page_number=row["page_number"],
            status=DocumentStatus(row["status"]),
            image_path=row["image_path"],
            ocr_result=ocr_result,
            layout_data=layout_data,
            error_message=row["error_message"]
        )

    @staticmethod
    def to_document_entity(row: Row, pages_rows: list = None) -> Document:
        pages = []
        if pages_rows:
            pages = [DatabaseMapper.to_page_entity(p_row) for p_row in pages_rows]

        return Document(
            id=row["id"],
            filename=row["filename"],
            total_pages=row["total_pages"],
            file_path=row["file_path"],
            status=DocumentStatus(row["status"]),
            processed_pages=row["processed_pages"] or 0,
            engine=row["engine"],
            pages=pages,
            created_at=_utc(row["created_at"]),
            updated_at=_utc(row["updated_at"]),
        )

    @staticmethod
    def edits_to_json(edits: DocumentEdits) -> str:
        return json.dumps(asdict(edits), ensure_ascii=False)

    @staticmethod
    def edits_from_json(edits_json: str) -> DocumentEdits:
        data = json.loads(edits_json)
        # JSON object keys are strings
        return DocumentEdits(
            hidden_labels=tuple(data["hidden_labels"]),
            pages={
                int(number): PageEdits(
                    lines={int(index): text for index, text in page["lines"].items()},
                    deleted_lines=tuple(page["deleted_lines"]),
                    hidden_labels=tuple(page["hidden_labels"]),
                )
                for number, page in data["pages"].items()
            },
        )
