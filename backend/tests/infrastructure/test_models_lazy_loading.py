"""Backend'in OCR adaptörünü import etmek torch/Surya yüklememeli (Aşama 2.1).

Worker tarafının kendi testi: workers/surya/tests/test_worker_process.py.
"""

import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]


def test_importing_the_ocr_adapter_does_not_load_torch_or_surya():
    code = (
        "import sys; "
        "from infrastructure.ocr.surya_ocr_engine import SuryaOCREngine; "
        "import api.dependencies; "
        "print(sorted(m for m in ('torch', 'surya', 'transformers') if m in sys.modules))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, check=True
    ).stdout.strip()
    assert out == "[]"
