"""End to end: ``python -m restora_onnx`` as a child process. No model is loaded."""

import json
import subprocess
import sys
from pathlib import Path

from tests.contract import validate

WORKER_DIR = Path(__file__).resolve().parents[1]


def test_worker_answers_and_shuts_down_cleanly():
    calls = [("capabilities", {}), ("health", {}), ("recognize_batch", {"images": ["x.png"]}), ("shutdown", {})]
    requests = "".join(
        json.dumps({"jsonrpc": "2.0", "id": i, "method": m, "params": p}) + "\n" for i, (m, p) in enumerate(calls)
    )
    done = subprocess.run(
        [sys.executable, "-m", "restora_onnx"], cwd=WORKER_DIR, input=requests.encode(), capture_output=True, timeout=60
    )

    answers = {a["id"]: a for a in map(json.loads, done.stdout.splitlines())}
    assert done.returncode == 0
    assert answers[0]["result"]["engine"] == "ppocr"
    assert answers[0]["result"]["models_loaded"] is False
    assert answers[2]["error"]["code"] == -32001  # initialize first
    for id, (method, _) in enumerate(calls):
        if "result" in answers[id]:
            validate(f"{method}_result", answers[id]["result"])


def test_importing_the_worker_loads_no_heavy_library():
    code = (
        "import sys, restora_onnx.models, restora_onnx.ocr, restora_surya.server;"
        "print([m for m in ('onnxruntime', 'cv2', 'torch', 'surya') if m in sys.modules])"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=WORKER_DIR, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"
