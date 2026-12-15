"""`_group_lines_into_blocks` için golden testler.

İki fixture kaynağı vardır:
- `fixtures/layout_golden/`: elle hesaplanmış, repoya girilen sentetik vakalar.
- `fixtures/layout_golden_local/`: `tests/tools/capture_layout_golden.py` ile yerel
  `uploads/` klasöründen yakalanan gerçek sayfalar. Kitap içeriği taşıdığı için
  gitignore'dadır; klasör yoksa bu vakalar atlanır.

Aynı JSON dosyaları Aşama 4'te `restora-layout` crate'inin testlerinde de kullanılacak.
"""

import copy
import json
from pathlib import Path

import pytest

from restora_surya.ocr import _group_lines_into_blocks

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
CASES = sorted((FIXTURES / "layout_golden").glob("*.json")) + sorted(
    (FIXTURES / "layout_golden_local").glob("*.json")
)


@pytest.mark.parametrize("case_path", CASES, ids=[p.stem for p in CASES])
def test_matches_golden(case_path: Path):
    case = json.loads(case_path.read_text(encoding="utf-8"))
    text_lines = copy.deepcopy(case["text_lines"])

    blocks = _group_lines_into_blocks(text_lines, case["layout_blocks"])

    assert blocks == case["expected_blocks"], case.get("description", "")
    assert text_lines == case["text_lines"], "girdi satırları değiştirilmemeli"
