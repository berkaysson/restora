"""/ws/engine sends the engine status on connect and again when it changes."""

import asyncio

import pytest

from api.routers import engine_status
from application.use_cases.get_ocr_engine_status import GetOcrEngineStatusUseCase
from domain.value_objects.ocr_engine_status import OcrEngineStatus
from tests.fakes import FakeOCREngine


@pytest.mark.parametrize(
    "device, accelerator, name",
    [
        ("cuda: AMD Radeon RX 9060 XT", "gpu", "AMD Radeon RX 9060 XT"),
        ("cpu", "cpu", None),
        ("mps", "gpu", None),
        (None, None, None),
    ],
)
def test_accelerator_and_name_come_from_the_device(device, accelerator, name):
    status = OcrEngineStatus("ready", device)
    assert (status.accelerator, status.device_name) == (accelerator, name)


def test_only_changes_are_sent(monkeypatch):
    monkeypatch.setattr(engine_status, "CHECK_INTERVAL", 0)
    statuses = iter(
        [
            OcrEngineStatus("downloading", download="models", progress=40),
            OcrEngineStatus("starting"),
            OcrEngineStatus("starting"),
            OcrEngineStatus("ready", "cuda: Test GPU"),
            OcrEngineStatus("ready", "cuda: Test GPU"),
            OcrEngineStatus("stopped"),
        ]
    )
    engine = FakeOCREngine()
    engine.status = lambda: next(statuses)

    class Socket:
        sent = []

        async def send_json(self, data):
            self.sent.append(data)
            if data["state"] == "stopped":
                raise ConnectionError

    socket = Socket()
    with pytest.raises(ConnectionError):
        asyncio.run(engine_status._send_changes(socket, GetOcrEngineStatusUseCase(engine)))

    fast = {
        "id": "fast", "state": "installed", "download_size": 5, "recommended": True, "removable": True,
        "progress": None, "error": None, "error_detail": None,
    }
    nothing = {
        "accelerator": None, "device_name": None, "download": None, "progress": None,
        "engines": [fast], "selected": "fast",
    }
    assert socket.sent == [
        {**nothing, "state": "downloading", "download": "models", "progress": 40},
        {**nothing, "state": "starting"},
        {**nothing, "state": "ready", "accelerator": "gpu", "device_name": "Test GPU"},
        {**nothing, "state": "stopped"},
    ]
