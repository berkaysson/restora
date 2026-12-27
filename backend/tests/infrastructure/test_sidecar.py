"""The desktop shell starts the backend as a child process (restora_api.py)."""

import os
import subprocess
import sys
import urllib.request
from pathlib import Path

from infrastructure.ocr.worker_ocr_engine import EXE_ENV, WorkerOcrEngine
from server import READY_PREFIX

BACKEND = Path(__file__).resolve().parents[2]

CHILD = """
from server import run_sidecar

async def app(scope, receive, send):
    if scope["type"] == "lifespan":
        await receive()
        await send({"type": "lifespan.startup.complete"})
        await receive()
        print("CLEANUP", flush=True)
        await send({"type": "lifespan.shutdown.complete"})
        return
    await send({"type": "http.response.start", "status": 200,
                "headers": [(b"content-length", b"2")]})
    await send({"type": "http.response.body", "body": b"ok"})

run_sidecar(app)
"""


def test_reports_its_port_and_shuts_down_when_stdin_closes():
    process = subprocess.Popen(
        [sys.executable, "-c", CHILD],
        cwd=BACKEND,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        ready = process.stdout.readline()
        assert ready.startswith(READY_PREFIX)
        port = int(ready.removeprefix(READY_PREFIX))
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as response:
            assert response.read() == b"ok"
        output, _ = process.communicate(timeout=15)  # closes stdin
    finally:
        process.kill()
    assert "CLEANUP" in output
    assert process.returncode == 0


def test_uploads_are_served_from_the_working_directory(tmp_path):
    code = "import main; print(main.UPLOAD_DIR)"
    out = subprocess.run(
        [sys.executable, "-c", code],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(BACKEND)},
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert Path(out) == tmp_path / "uploads"


def test_a_packaged_worker_can_be_set_from_the_environment(tmp_path, monkeypatch):
    exe = tmp_path / "surya-worker.exe"
    monkeypatch.setenv(EXE_ENV, str(exe))
    engine = WorkerOcrEngine()
    assert engine._command == [str(exe)]
    assert engine._cwd == tmp_path
