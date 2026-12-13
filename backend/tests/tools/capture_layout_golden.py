"""Yerel OCR çıktılarından `_group_lines_into_blocks` için golden fixture üretir.

Her `uploads/<job>/pages/page_XXX_ocr.json` dosyasındaki `layout.lines` (Surya text
lines) ve `layout.blocks` (Surya layout blokları), gruplama fonksiyonunun birebir
girdileridir. Beklenen çıktı, fonksiyonun *bugünkü* sonucudur; amaç davranışı
dondurmak, doğruluğunu iddia etmek değildir.

Kullanım (backend/ klasöründen):
    venv/Scripts/python.exe -m tests.tools.capture_layout_golden
    venv/Scripts/python.exe -m tests.tools.capture_layout_golden --uploads uploads --out tests/fixtures/layout_golden_local

Not: Üretilen dosyalar kitap metni içerir; varsayılan çıktı klasörü gitignore'dadır.
"""

import argparse
import copy
import json
import sys
import types
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_OUT = BACKEND_DIR / "tests" / "fixtures" / "layout_golden_local"


def _import_grouping():
    # engine paketini import etmek Surya modellerini yükler; burada gerek yok.
    stub = types.ModuleType("engine.models")
    stub.foundation_predictor = stub.rec_predictor = stub.det_predictor = None
    stub.layout_predictor = None
    stub.load_models = lambda: None
    sys.modules.setdefault("engine.models", stub)
    sys.path.insert(0, str(BACKEND_DIR))
    from engine.ocr import _group_lines_into_blocks

    return _group_lines_into_blocks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--uploads", type=Path, default=BACKEND_DIR / "uploads")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    group = _import_grouping()
    args.out.mkdir(parents=True, exist_ok=True)

    written = skipped = 0
    for ocr_path in sorted(args.uploads.glob("*/pages/page_*_ocr.json")):
        layout = json.loads(ocr_path.read_text(encoding="utf-8")).get("layout", {})
        lines = layout.get("lines", layout.get("text_lines"))
        layout_blocks = layout.get("blocks", layout.get("layout_blocks"))
        if lines is None or layout_blocks is None:
            skipped += 1
            continue

        job_id = ocr_path.parent.parent.name
        case = {
            "description": f"Yakalandı: {job_id}/{ocr_path.name}",
            "text_lines": lines,
            "layout_blocks": layout_blocks,
            "expected_blocks": group(copy.deepcopy(lines), layout_blocks),
        }
        target = args.out / f"{job_id[:8]}_{ocr_path.stem}.json"
        target.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
        written += 1

    print(f"{written} fixture yazıldı, {skipped} dosya atlandı -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
