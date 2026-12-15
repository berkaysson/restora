"""End to end: run ``python -m restora_surya`` as a child process and talk JSON-RPC to it.

No models are loaded, so this runs without torch or a GPU.
"""

import json
import subprocess
import sys
from pathlib import Path

from tests.contract import validate_response

WORKER_DIR = Path(__file__).resolve().parents[1]


def start():
    return subprocess.Popen(
        [sys.executable, "-m", "restora_surya"],
        cwd=WORKER_DIR,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def send(proc, id, method, params=None):
    request = {"jsonrpc": "2.0", "id": id, "method": method}
    if params is not None:
        request["params"] = params
    proc.stdin.write(json.dumps(request).encode() + b"\n")
    proc.stdin.flush()
    response = json.loads(proc.stdout.readline())
    validate_response(method, response)
    assert response["id"] == id
    return response


def test_worker_answers_and_shuts_down_cleanly():
    proc = start()
    try:
        caps = send(proc, 1, "capabilities")["result"]
        assert caps["protocol"] == "ocr-worker.v1"
        assert caps["models_loaded"] is False

        health = send(proc, 2, "health")["result"]
        assert health["status"] == "ok"

        not_ready = send(proc, 3, "recognize_batch", {"images": ["x.png"]})
        assert not_ready["error"]["code"] == -32001

        assert send(proc, 4, "shutdown")["result"] == {}
        out, err = proc.communicate(timeout=30)
    finally:
        if proc.poll() is None:
            proc.kill()

    assert proc.returncode == 0
    assert out == b""  # nothing but protocol lines on stdout
    assert b"OCR worker ready" in err


def test_worker_exits_when_stdin_closes():
    proc = start()
    try:
        out, _ = proc.communicate(input=b"", timeout=30)
    finally:
        if proc.poll() is None:
            proc.kill()

    assert proc.returncode == 0
    assert out == b""


def test_importing_the_worker_does_not_load_torch_or_surya():
    code = (
        "import sys; import restora_surya, restora_surya.server, restora_surya.ocr, restora_surya.models; "
        "print(sorted(m for m in ('torch', 'surya', 'transformers') if m in sys.modules))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=WORKER_DIR, capture_output=True, text=True, check=True
    ).stdout.strip()
    assert out == "[]"


def test_models_are_not_loaded_until_asked():
    from restora_surya import models

    assert models.models_loaded() is False
