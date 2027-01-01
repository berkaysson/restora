import json
import sqlite3
import threading
from contextlib import contextmanager
from typing import Iterator, List, Optional, Tuple
from domain.entities.document import Document
from domain.entities.page import Page
from domain.interfaces import IDocumentRepository
from domain.value_objects.document_edits import DocumentEdits
from domain.value_objects.document_status import DocumentStatus
from infrastructure.database.mappers import DatabaseMapper
import database

class SqliteDocumentRepository(IDocumentRepository):
    """SQLite kullanarak IDocumentRepository arayüzünü uygular.

    Tek, uzun ömürlü bir bağlantı kullanır: her çağrıda bağlantı açıp kapatmanın
    (~2–3 ms) sabit yükü ortadan kalkar. Bağlantı ilk kullanımda açılır,
    thread'ler arasında paylaşılabilir ve bir kilitle seri hale getirilir.
    """

    def __init__(self) -> None:
        self._conn: Optional[sqlite3.Connection] = None
        self._lock = threading.RLock()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            if self._conn is None:
                self._conn = database.get_db_connection(check_same_thread=False)
            yield self._conn

    def close(self) -> None:
        """Bağlantıyı kapatır; sonraki çağrı yeni bir bağlantı açar."""
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def save(self, document: Document) -> None:
        with self._connection() as conn:
            with conn:
                # 1. Document tablosuna kaydet/güncelle
                conn.execute(
                    """INSERT INTO documents (id, filename, total_pages, processed_pages, status, file_path, engine)
                       VALUES (?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(id) DO UPDATE SET
                       processed_pages = excluded.processed_pages,
                       status = excluded.status,
                       updated_at = CURRENT_TIMESTAMP""",
                    (document.id, document.filename, document.total_pages, 
                     document.processed_pages, document.status.value, document.file_path,
                     document.engine)
                )

                # 2. Page'leri kaydet/güncelle
                for page in document.pages:
                    layout_json = None
                    if page.layout_data:
                        layout_json = json.dumps({
                            "width": page.layout_data.width,
                            "height": page.layout_data.height,
                            "layout_blocks": page.layout_data.blocks,
                            "text_lines": page.layout_data.lines
                        }, ensure_ascii=False)

                    ocr_text = page.ocr_result.text if page.ocr_result else None
                    confidence = page.ocr_result.confidence if page.ocr_result else None
                    proc_time = page.ocr_result.processing_time if page.ocr_result else None

                    conn.execute(
                        """INSERT INTO processed_pages 
                           (document_id, page_number, status, image_path, ocr_text, layout_json, confidence_score, processing_time, error_message)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                           ON CONFLICT(document_id, page_number) DO UPDATE SET
                           status = excluded.status,
                           image_path = excluded.image_path,
                           ocr_text = excluded.ocr_text,
                           layout_json = excluded.layout_json,
                           confidence_score = excluded.confidence_score,
                           processing_time = excluded.processing_time,
                           error_message = excluded.error_message,
                           updated_at = CURRENT_TIMESTAMP""",
                        (page.document_id, page.page_number, page.status.value, page.image_path,
                         ocr_text, layout_json, confidence, proc_time, page.error_message)
                    )

    def get_by_id(self, job_id: str) -> Optional[Document]:
        with self._connection() as conn:
            doc_row = conn.execute("SELECT * FROM documents WHERE id = ?", (job_id,)).fetchone()
            if not doc_row:
                return None

            pages_rows = conn.execute(
                "SELECT * FROM processed_pages WHERE document_id = ? ORDER BY page_number", 
                (job_id,)
            ).fetchall()

            return DatabaseMapper.to_document_entity(doc_row, pages_rows)

    def list_all(self) -> List[Document]:
        with self._connection() as conn:
            rows = conn.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()
            return [DatabaseMapper.to_document_entity(row) for row in rows]

    def delete(self, job_id: str) -> None:
        with self._connection() as conn:
            with conn:
                conn.execute("DELETE FROM documents WHERE id = ?", (job_id,))
                # Foreign key ON DELETE CASCADE olduğu varsayılıyor, 
                # ama garantiye almak için manuel de silinebilir.

    def save_page(self, page) -> None:
        """
        Tek bir sayfanın tüm alanlarını UPSERT eder.
        ProcessPageUseCase içindeki hot-path'te N+1 sorgu yerine 1 sorgu çalışır.
        """
        with self._connection() as conn:
            with conn:
                layout_json = None
                if page.layout_data:
                    layout_json = json.dumps({
                        "width": page.layout_data.width,
                        "height": page.layout_data.height,
                        "layout_blocks": page.layout_data.blocks,
                        "text_lines": page.layout_data.lines,
                    }, ensure_ascii=False)

                ocr_text  = page.ocr_result.text            if page.ocr_result else None
                confidence = page.ocr_result.confidence     if page.ocr_result else None
                proc_time  = page.ocr_result.processing_time if page.ocr_result else None

                conn.execute(
                    """INSERT INTO processed_pages
                       (document_id, page_number, status, image_path,
                        ocr_text, layout_json, confidence_score, processing_time, error_message)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(document_id, page_number) DO UPDATE SET
                           status            = excluded.status,
                           image_path        = excluded.image_path,
                           ocr_text          = excluded.ocr_text,
                           layout_json       = excluded.layout_json,
                           confidence_score  = excluded.confidence_score,
                           processing_time   = excluded.processing_time,
                           error_message     = excluded.error_message,
                           updated_at        = CURRENT_TIMESTAMP""",
                    (page.document_id, page.page_number, page.status.value, page.image_path,
                     ocr_text, layout_json, confidence, proc_time, page.error_message),
                )

    def get_summary(self, job_id: str) -> Optional[Document]:
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (job_id,)).fetchone()
            return DatabaseMapper.to_document_entity(row) if row else None

    def get_page(self, job_id: str, page_number: int) -> Optional[Page]:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT * FROM processed_pages WHERE document_id = ? AND page_number = ?",
                (job_id, page_number),
            ).fetchone()
            return DatabaseMapper.to_page_entity(row) if row else None

    def count_completed_pages(self, job_id: str) -> int:
        with self._connection() as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM processed_pages WHERE document_id = ? AND status = ?",
                (job_id, DocumentStatus.COMPLETED.value),
            ).fetchone()[0]

    def count_finished_pages(self, job_id: str) -> Tuple[int, int]:
        with self._connection() as conn:
            row = conn.execute(
                """SELECT COALESCE(SUM(status = ?), 0), COALESCE(SUM(status = ?), 0)
                   FROM processed_pages WHERE document_id = ?""",
                (DocumentStatus.COMPLETED.value, DocumentStatus.FAILED.value, job_id),
            ).fetchone()
            return int(row[0]), int(row[1])

    def list_unfinished_pages(self) -> List[Tuple[Page, str]]:
        # created_at saniye çözünürlüklü; aynı saniyedeki dokümanlar rowid ile sıralanır.
        with self._connection() as conn:
            rows = conn.execute(
                """SELECT p.*, d.file_path AS document_file_path
                   FROM processed_pages p
                   JOIN documents d ON d.id = p.document_id
                   WHERE p.status IN (?, ?)
                   ORDER BY d.created_at, d.rowid, p.page_number""",
                (DocumentStatus.PENDING.value, DocumentStatus.PROCESSING.value),
            ).fetchall()
            return [
                (DatabaseMapper.to_page_entity(row), row["document_file_path"])
                for row in rows
            ]

    def get_edits(self, job_id: str) -> DocumentEdits:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT edits_json FROM document_edits WHERE document_id = ?", (job_id,)
            ).fetchone()
            return DatabaseMapper.edits_from_json(row["edits_json"]) if row else DocumentEdits()

    def save_edits(self, job_id: str, edits: DocumentEdits) -> None:
        with self._connection() as conn:
            with conn:
                conn.execute(
                    """INSERT INTO document_edits (document_id, edits_json) VALUES (?, ?)
                       ON CONFLICT(document_id) DO UPDATE SET
                           edits_json = excluded.edits_json,
                           updated_at = CURRENT_TIMESTAMP""",
                    (job_id, DatabaseMapper.edits_to_json(edits)),
                )

    def update_document_progress(self, job_id: str, processed_pages: int, status) -> None:
        """
        Sadece dokümanın processed_pages ve status alanlarını günceller.
        1 UPDATE sorgusu — tüm sayfaları yeniden yazmaz.
        """
        with self._connection() as conn:
            with conn:
                conn.execute(
                    """UPDATE documents
                       SET processed_pages = ?,
                           status          = ?,
                           updated_at      = CURRENT_TIMESTAMP
                       WHERE id = ?""",
                    (processed_pages, status.value, job_id),
                )

