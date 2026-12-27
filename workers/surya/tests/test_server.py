"""WorkerServer: JSON-RPC handling with fake models/OCR; every message checked against the contract."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from jsonschema import ValidationError

from restora_surya import PROTOCOL
from restora_surya.server import WorkerServer
from tests.contract import validate, validate_request, validate_response

LAYOUT = {
    "text_lines": [
        {
            "text": "satır",
            "confidence": 0.9,
            "bbox": [0, 0, 10, 10],
            "polygon": [],
            "chars": [],
            "original_text_good": True,
            "words": [],
            "layout_labels": ["Text"],
            "position": 0,
        }
    ],
    "layout_blocks": [{"label": "Text", "confidence": 1.0, "bbox": [0, 0, 10, 10], "polygon": [], "position": 0}],
    "blocks": [],
    "width": 10,
    "height": 10,
}


class FakeModels:
    def __init__(self, loads=True):
        self.loaded = False
        self.loads = loads
        self.load_calls = 0

    def models_loaded(self):
        return self.loaded

    def load_models(self):
        self.load_calls += 1
        self.loaded = self.loads
        return self.loads


class FakeOcr:
    OCR_BATCH_SIZE = 3

    def __init__(self):
        self.seen = []
        self.warm_ups = 0

    async def warm_up(self):
        self.warm_ups += 1

    async def run_ocr(self, path):
        self.seen.append(path)
        await asyncio.sleep(0)
        if path.endswith("missing.png"):
            raise FileNotFoundError(path)
        return f"metin {path}", LAYOUT


def run(requests, models=None, ocr=None):
    """Feed request objects (or raw lines) to a server; return responses by id."""
    models = models or FakeModels()
    ocr = ocr or FakeOcr()
    lines = []

    async def main():
        server = WorkerServer(lines.append, models=models, ocr=ocr, device=lambda: "cpu")
        for request in requests:
            raw = request if isinstance(request, bytes) else json.dumps(request).encode()
            server.handle_line(raw)
            await server.drain()
        return server

    server = asyncio.run(main())
    responses = [json.loads(line) for line in lines]
    assert all(line.endswith(b"\n") and line.count(b"\n") == 1 for line in lines)
    return responses, server


def call(method, params=None, id=1):
    request = {"jsonrpc": "2.0", "id": id, "method": method}
    if params is not None:
        request["params"] = params
    validate_request(request)
    return request


def only(responses):
    assert len(responses) == 1
    return responses[0]


def test_capabilities_before_initialize():
    response = only(run([call("capabilities")])[0])

    validate_response("capabilities", response)
    assert response["result"] == {
        "protocol": PROTOCOL,
        "engine": "surya",
        "engine_version": response["result"]["engine_version"],
        "max_batch": 3,
        "languages": None,
        "models_loaded": False,
        "device": None,
    }


def test_initialize_loads_models_once_and_reports_the_device():
    models = FakeModels()
    responses, _ = run([call("initialize", id=1), call("initialize", id=2), call("capabilities", id=3)], models=models)

    for response, method in zip(responses, ("initialize", "initialize", "capabilities")):
        validate_response(method, response)
    assert responses[0]["result"] == {"models_loaded": True, "device": "cpu"}
    assert responses[2]["result"]["device"] == "cpu"


def test_initialize_failure_is_an_error():
    response = only(run([call("initialize")], models=FakeModels(loads=False))[0])

    validate_response("initialize", response)
    assert response["error"]["code"] == -32002


def test_recognize_needs_initialize_first():
    response = only(run([call("recognize_batch", {"images": ["a.png"]})])[0])

    validate_response("recognize_batch", response)
    assert response["error"]["code"] == -32001


def test_recognize_batch_returns_pages_in_request_order():
    models = FakeModels()
    models.loaded = True
    ocr = FakeOcr()
    response = only(run([call("recognize_batch", {"images": ["a.png", "b.png", "c.png"]})], models, ocr)[0])

    validate_response("recognize_batch", response)
    pages = response["result"]["pages"]
    assert [p["image"] for p in pages] == ["a.png", "b.png", "c.png"]
    assert [p["text"] for p in pages] == ["metin a.png", "metin b.png", "metin c.png"]
    assert pages[0]["layout"] == LAYOUT


def test_a_page_that_cannot_be_read_does_not_fail_the_others():
    models = FakeModels()
    models.loaded = True
    response = only(run([call("recognize_batch", {"images": ["a.png", "missing.png"]})], models)[0])

    validate_response("recognize_batch", response)
    ok, broken = response["result"]["pages"]
    assert ok["text"] == "metin a.png"
    assert broken == {"image": "missing.png", "error": "FileNotFoundError: missing.png"}


@pytest.mark.parametrize("params", [{}, {"images": []}, {"images": "a.png"}, {"images": [1]}])
def test_recognize_batch_rejects_bad_params(params):
    models = FakeModels()
    models.loaded = True
    request = {"jsonrpc": "2.0", "id": 7, "method": "recognize_batch", "params": params}
    with pytest.raises(ValidationError):
        validate("recognize_batch_params", params)

    response = only(run([request], models)[0])

    validate_response("recognize_batch", response)
    assert response["error"]["code"] == -32602
    assert response["id"] == 7


def test_health_and_shutdown():
    responses, server = run([call("health", id=1), call("shutdown", id=2)])

    validate_response("health", responses[0])
    validate_response("shutdown", responses[1])
    assert responses[0]["result"] == {"status": "ok", "models_loaded": False, "requests_in_flight": 0}
    assert responses[1]["result"] == {}
    assert server.stopping.is_set()


@pytest.mark.parametrize(
    "line, code, request_id",
    [
        (b"{not json", -32700, None),
        (b'"just a string"', -32600, None),
        (b'{"jsonrpc": "1.0", "id": 1, "method": "health"}', -32600, 1),
        (b'{"jsonrpc": "2.0", "method": "health"}', -32600, None),
        (b'{"jsonrpc": "2.0", "id": true, "method": "health"}', -32600, None),
        (b'{"jsonrpc": "2.0", "id": 4, "method": "dance"}', -32601, 4),
        (b'{"jsonrpc": "2.0", "id": 5, "method": "health", "params": [1]}', -32602, 5),
    ],
)
def test_protocol_errors(line, code, request_id):
    response = only(run([line])[0])

    validate("error_response", response)
    assert response["error"]["code"] == code
    assert response["id"] == request_id


def test_blank_lines_are_ignored():
    assert run([b"\n", b"   \n"])[0] == []


def test_an_unexpected_failure_answers_internal_error():
    class Broken(FakeModels):
        def models_loaded(self):
            raise RuntimeError("boom")

    response = only(run([call("health")], models=Broken())[0])

    validate("error_response", response)
    assert response["error"]["code"] == -32603


def test_concurrent_requests_are_all_answered():
    models = FakeModels()
    models.loaded = True
    lines = []

    async def main():
        server = WorkerServer(lines.append, models=models, ocr=FakeOcr(), device=lambda: "cpu")
        for i in range(5):
            server.handle_line(json.dumps(call("recognize_batch", {"images": [f"{i}.png"]}, id=i)).encode())
        await server.drain()

    asyncio.run(main())
    responses = {json.loads(line)["id"]: json.loads(line) for line in lines}
    assert sorted(responses) == [0, 1, 2, 3, 4]
    assert all(r["result"]["pages"][0]["image"] == f"{i}.png" for i, r in responses.items())


def test_contract_layout_matches_real_run_ocr_output(tmp_path, monkeypatch):
    """The layout schema must accept what run_ocr really produces."""
    from PIL import Image

    from restora_surya import models, ocr
    from restora_surya.batcher import GpuBatcher

    line = SimpleNamespace(text="a", confidence=0.5, bbox=[0, 0, 5, 5], polygon=[[0, 0]])
    block = SimpleNamespace(label="Text", confidence=0.9, bbox=[0, 0, 10, 10], polygon=[], position=0)
    monkeypatch.setattr(models, "det_predictor", object())
    monkeypatch.setattr(models, "rec_predictor", lambda images, det_predictor=None: [SimpleNamespace(text_lines=[line])])
    monkeypatch.setattr(models, "layout_predictor", lambda images: [SimpleNamespace(bboxes=[block])])
    monkeypatch.setattr(ocr, "_batcher", GpuBatcher(ocr._infer_batch, 1))
    path = tmp_path / "p.png"
    Image.new("RGB", (20, 20), "white").save(path)

    _, layout = asyncio.run(ocr.run_ocr(str(path)))

    validate("layout", layout)


def _initialize(device, ocr, times=1):
    async def main():
        server = WorkerServer(lambda line: None, models=FakeModels(), ocr=ocr, device=lambda: device)
        for _ in range(times):
            await server.initialize({})
        if server._warm_up_task:
            await server._warm_up_task

    asyncio.run(main())
    return ocr.warm_ups


def test_the_gpu_is_warmed_up_once_after_the_models_load():
    assert _initialize("cuda: AMD Radeon RX 9060 XT", FakeOcr(), times=2) == 1


def test_a_cpu_is_not_warmed_up():
    assert _initialize("cpu", FakeOcr()) == 0


def test_a_failed_warm_up_does_not_stop_the_worker():
    class Failing(FakeOcr):
        async def warm_up(self):
            raise RuntimeError("out of memory")

    _initialize("cuda: x", Failing())
