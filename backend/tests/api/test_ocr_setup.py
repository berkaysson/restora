"""POST /ocr/setup is the user's yes to the download."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.dependencies import get_ocr_engine
from api.router import api_router
from domain.value_objects.ocr_engine_status import OcrEngineStatus, OcrSetup
from application.dto.engine_dto import OcrEngineStatusDTO
from tests.fakes import FakeOCREngine


def test_the_endpoint_approves_the_setup():
    engine = FakeOCREngine()
    app = FastAPI()
    app.include_router(api_router)
    app.dependency_overrides[get_ocr_engine] = lambda: engine
    assert TestClient(app).post("/ocr/setup").status_code == 202
    assert engine.setup_approved


def test_the_status_carries_the_setup():
    setup = OcrSetup(total_bytes=4, done_bytes=1, disk_bytes=9, gpu=True, error="space")
    status = OcrEngineStatusDTO.from_domain(OcrEngineStatus("setup_required", setup=setup))
    assert status.model_dump()["setup"] == {
        "total_bytes": 4, "done_bytes": 1, "disk_bytes": 9, "gpu": True,
        "error": "space", "error_detail": None,
    }
