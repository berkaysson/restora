"""`engine` import'u torch/Surya yüklememeli (Aşama 2.1); modeller yalnızca load_models() ile."""

import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]


def test_importing_the_engine_does_not_load_torch_or_surya():
    code = (
        "import sys; import engine, engine.models, engine.ocr; "
        "from infrastructure.ocr.surya_ocr_engine import SuryaOCREngine; "
        "print(sorted(m for m in ('torch', 'surya', 'transformers') if m in sys.modules))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, check=True
    ).stdout.strip()
    assert out == "[]"


def test_models_are_not_loaded_until_asked():
    from engine import models

    assert models.models_loaded() is False
