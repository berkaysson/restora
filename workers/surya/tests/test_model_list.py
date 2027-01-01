"""The backend's list of models is what this Surya version downloads."""

import json
from pathlib import Path

import pytest

PACKAGE_LIST = Path(__file__).resolve().parents[3] / "backend/infrastructure/ocr/worker_packages.json"


def test_the_backend_lists_the_models_surya_uses():
    settings = pytest.importorskip("surya.settings").settings
    used = {
        settings.FOUNDATION_MODEL_CHECKPOINT,
        settings.RECOGNITION_MODEL_CHECKPOINT,
        settings.DETECTOR_MODEL_CHECKPOINT,
        settings.LAYOUT_MODEL_CHECKPOINT,
    }
    listed = json.loads(PACKAGE_LIST.read_text(encoding="utf-8"))["models"]
    assert {f"s3://{model['path']}" for model in listed} == used
