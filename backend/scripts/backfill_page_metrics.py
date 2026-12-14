"""Tek seferlik düzeltme (E9): eski sayfaların confidence ve processing_time değerleri.

E9'dan önce her sayfanın confidence'ı sabit 0.95, processing_time'ı 0 yazılıyordu.
Bu script tamamlanmış her sayfa için:
  - confidence_score  ← layout_json'daki satır confidence'larının ortalaması
  - processing_time   ← DB'de 0/NULL ise sayfanın OCR JSON dosyasındaki ölçülen süre

Önce DB'nin yedeğini alır. Varsayılan olarak yalnızca raporlar; yazmak için --apply.

Kullanım (backend/ içinden):
    venv\\Scripts\\python.exe scripts\\backfill_page_metrics.py            # kuru çalışma
    venv\\Scripts\\python.exe scripts\\backfill_page_metrics.py --apply
"""

import argparse
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from domain.value_objects.ocr_result import average_line_confidence  # noqa: E402


def _lines_from_layout(layout_json):
    if not layout_json:
        return []
    try:
        data = json.loads(layout_json)
    except (json.JSONDecodeError, TypeError):
        return []
    return data.get("lines", data.get("text_lines", [])) or []


def _measured_time(file_path, page_number):
    if not file_path:
        return None
    ocr_path = os.path.join(
        os.path.dirname(file_path), "pages", f"page_{page_number:03d}_ocr.json"
    )
    try:
        with open(ocr_path, encoding="utf-8") as f:
            value = json.load(f).get("processing_time")
    except (OSError, json.JSONDecodeError):
        return None
    return float(value) if isinstance(value, (int, float)) and value > 0 else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", default="restora.db")
    parser.add_argument("--apply", action="store_true", help="Değişiklikleri yaz")
    args = parser.parse_args()

    if not os.path.exists(args.db):
        print(f"DB bulunamadı: {args.db}")
        return 1

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """SELECT p.id, p.page_number, p.layout_json, p.confidence_score,
                  p.processing_time, d.file_path
           FROM processed_pages p JOIN documents d ON d.id = p.document_id
           WHERE p.status = 'completed'"""
    ).fetchall()

    updates = []
    conf_changed = time_filled = 0
    for row in rows:
        confidence = average_line_confidence(_lines_from_layout(row["layout_json"]))
        processing_time = row["processing_time"]
        if not processing_time:
            measured = _measured_time(row["file_path"], row["page_number"])
            if measured is not None:
                processing_time = measured
                time_filled += 1
        if row["confidence_score"] is None or abs(row["confidence_score"] - confidence) > 1e-9:
            conf_changed += 1
        updates.append((confidence, processing_time, row["id"]))

    print(f"Tamamlanmış sayfa: {len(rows)}")
    print(f"confidence değişecek: {conf_changed}")
    print(f"processing_time OCR JSON'dan doldurulacak: {time_filled}")
    if updates:
        confs = [u[0] for u in updates]
        print(f"Yeni confidence: min {min(confs):.3f} · ort {sum(confs) / len(confs):.3f} · max {max(confs):.3f}")

    if not args.apply:
        print("Kuru çalışma; yazmak için --apply.")
        conn.close()
        return 0

    # WAL modunda düz dosya kopyası -wal'daki son yazmaları kaçırabilir; backup API'si kaçırmaz.
    backup = os.path.splitext(args.db)[0] + "-before-e9.db.bak"
    with sqlite3.connect(backup) as dst:
        conn.backup(dst)
    dst.close()
    print(f"Yedek: {backup}")

    with conn:
        conn.executemany(
            "UPDATE processed_pages SET confidence_score = ?, processing_time = ? WHERE id = ?",
            updates,
        )
    conn.close()
    print(f"{len(updates)} sayfa güncellendi.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
