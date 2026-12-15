"""OCR runs in the worker process: the backend must not import torch, Surya or
the worker package (Aşama 2.3). The worker's own test:
workers/surya/tests/test_worker_process.py."""

import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]


def test_the_app_does_not_import_torch_surya_or_the_worker():
    code = (
        "import sys; "
        "import main, api.dependencies; "
        "api.dependencies.get_ocr_engine(); "
        "print(sorted(m for m in ('torch', 'surya', 'transformers', 'restora_surya') "
        "if m in sys.modules))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, check=True
    ).stdout.strip()
    assert out.splitlines()[-1] == "[]"
