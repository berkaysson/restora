import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "backfill_page_metrics.py"


@pytest.fixture
def legacy_db(sqlite_db, tmp_path):
    """E9 öncesi gibi: sabit 0.95 confidence ve 0 süre; OCR JSON'unda ölçülen süre var."""
    job_dir = tmp_path / "uploads" / "job-1"
    (job_dir / "pages").mkdir(parents=True)
    (job_dir / "pages" / "page_001_ocr.json").write_text(
        json.dumps({"processing_time": 3.25}), encoding="utf-8"
    )
    layout = json.dumps({"width": 1, "height": 1, "layout_blocks": [],
                         "text_lines": [{"confidence": 0.4}, {"confidence": 0.8}]})
    with sqlite3.connect(sqlite_db) as conn:
        conn.execute(
            "INSERT INTO documents (id, filename, total_pages, file_path) VALUES (?, ?, ?, ?)",
            ("job-1", "k.pdf", 3, str(job_dir / "k.pdf")),
        )
        conn.executemany(
            """INSERT INTO processed_pages
               (document_id, page_number, status, layout_json, confidence_score, processing_time)
               VALUES ('job-1', ?, ?, ?, ?, ?)""",
            [
                (1, "completed", layout, 0.95, 0.0),
                (2, "completed", json.dumps({"text_lines": []}), 0.95, 2.0),
                (3, "pending", None, None, None),
            ],
        )
    return sqlite_db


def _run(db, *extra):
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--db", str(db), *extra],
        capture_output=True, text=True, encoding="utf-8", check=True,
        # Python < 3.15 Windows'ta çıktıyı yerel kod sayfasıyla yazar; UTF-8'e zorla.
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    ).stdout


def _rows(db):
    with sqlite3.connect(db) as conn:
        return conn.execute(
            "SELECT page_number, confidence_score, processing_time FROM processed_pages ORDER BY page_number"
        ).fetchall()


def test_dry_run_changes_nothing(legacy_db):
    before = _rows(legacy_db)

    out = _run(legacy_db)

    assert "confidence değişecek: 2" in out
    assert _rows(legacy_db) == before
    assert not Path(str(legacy_db)[:-3] + "-before-e9.db.bak").exists()


def test_apply_backfills_and_keeps_backup(legacy_db):
    before = _rows(legacy_db)

    _run(legacy_db, "--apply")

    rows = _rows(legacy_db)
    assert rows[0] == (1, pytest.approx(0.6), 3.25)   # süre OCR JSON'dan
    assert rows[1] == (2, 0.0, 2.0)                   # satırsız sayfa, mevcut süre korunur
    assert rows[2] == (3, None, None)                 # tamamlanmamış sayfaya dokunulmaz
    backup = Path(str(legacy_db)[:-3] + "-before-e9.db.bak")
    with sqlite3.connect(backup) as conn:
        assert conn.execute(
            "SELECT page_number, confidence_score, processing_time FROM processed_pages ORDER BY page_number"
        ).fetchall() == before
