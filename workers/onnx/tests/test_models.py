"""Downloading the models from a local server."""

import hashlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from restora_onnx import models
from restora_onnx.models import ModelFile

CONTENT = {"/a/resolve/r1/x.onnx": b"weights" * 1000, "/a/resolve/r1/x.yml": b"config"}


def listed(name, data=None):
    data = data if data is not None else CONTENT[f"/a/resolve/r1/{name}"]
    return ModelFile("a", "r1", name, len(data), hashlib.sha256(data).hexdigest())


@pytest.fixture
def server():
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path)
            body = CONTENT[self.path]
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}", requests
    http.shutdown()
    http.server_close()


def test_missing_files_are_downloaded_once(tmp_path, server):
    url, requests = server
    files = (listed("x.onnx"), listed("x.yml"))

    models.download(tmp_path, url, files)
    models.download(tmp_path, url, files)

    assert (tmp_path / "a/x.onnx").read_bytes() == CONTENT["/a/resolve/r1/x.onnx"]
    assert sorted(p.name for p in (tmp_path / "a").iterdir()) == ["x.onnx", "x.yml"]
    assert len(requests) == 2
    assert models.download_progress is None


def test_a_damaged_file_is_not_kept(tmp_path, server):
    url, _ = server
    wrong = listed("x.yml")._replace(sha256="0" * 64)

    with pytest.raises(OSError, match="damaged"):
        models.download(tmp_path, url, (wrong,))

    assert list((tmp_path / "a").iterdir()) == []
    assert models.download_progress is None


def test_the_app_chooses_the_folder(tmp_path):
    assert models.models_folder({"MODEL_CACHE_DIR": str(tmp_path)}) == tmp_path / "ppocr"


def test_a_failed_download_fails_initialize(monkeypatch):
    def fail(folder):
        raise OSError("no connection")

    monkeypatch.setattr(models, "download", fail)
    assert models.load_models() is False
    assert models.models_loaded() is False
