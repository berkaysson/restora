"""Model download against a local HTTP server that supports ranges."""

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from restora_surya import download
from restora_surya.download import download_models

FILES = {"model.safetensors": bytes(range(256)) * 20000, "config.json": b"{}"}


@pytest.fixture
def server():
    requests = []
    drops = []  # paths whose next GET breaks off half way

    class Handler(BaseHTTPRequestHandler):
        def _send(self, body):
            name = self.path.rsplit("/", 1)[1]
            data = json.dumps({"files": list(FILES)}).encode() if name == "manifest.json" else FILES[name]
            start = 0
            if match := re.match(r"bytes=(\d+)-", self.headers.get("Range", "")):
                start = int(match[1])
            requests.append((self.command, self.path, start))
            self.send_response(206 if start else 200)
            self.send_header("Content-Length", str(len(data) - start))
            self.end_headers()
            if body:
                rest = data[start:]
                if self.path in drops:
                    drops.remove(self.path)
                    rest = rest[: len(rest) // 2]
                    self.close_connection = True
                self.wfile.write(rest)

        def do_GET(self):
            self._send(True)

        def do_HEAD(self):
            self._send(False)

        def log_message(self, *args):
            pass

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}", requests, drops
    http.shutdown()
    http.server_close()


def _download(url, folder):
    seen = []
    download_models(["s3://a/1", "s3://a/1", "s3://b/2"], str(folder), url, lambda *p: seen.append(p))
    return seen


def test_downloads_every_checkpoint_once_and_reports_progress(server, tmp_path):
    url, requests, _ = server
    seen = _download(url, tmp_path)
    for checkpoint in ("a/1", "b/2"):
        for name, data in FILES.items():
            assert (tmp_path / checkpoint / name).read_bytes() == data
        assert (tmp_path / checkpoint / "manifest.json").exists()
    total = 2 * sum(map(len, FILES.values()))
    assert seen[-1] == (total, total)
    assert [done for done, _ in seen] == sorted(done for done, _ in seen)

    requests.clear()
    assert _download(url, tmp_path) == []
    assert requests == []  # complete: works offline


def test_a_dropped_connection_is_retried_where_it_stopped(server, tmp_path, monkeypatch):
    url, requests, drops = server
    monkeypatch.setattr(download, "RETRY_DELAY", 0)
    drops += ["/a/1/model.safetensors"] * 2
    _download(url, tmp_path)
    assert (tmp_path / "a/1/model.safetensors").read_bytes() == FILES["model.safetensors"]
    starts = [start for method, path, start in requests if (method, path) == ("GET", "/a/1/model.safetensors")]
    assert len(starts) == 3 and starts == sorted(set(starts))


def test_continues_a_download_from_an_earlier_run(server, tmp_path):
    url, requests, _ = server
    data = FILES["model.safetensors"]
    (tmp_path / "a/1").mkdir(parents=True)
    (tmp_path / "a/1/model.safetensors.part").write_bytes(data[:1_000_000])
    seen = _download(url, tmp_path)
    assert (tmp_path / "a/1/model.safetensors").read_bytes() == data
    assert ("GET", "/a/1/model.safetensors", 1_000_000) in requests
    assert seen[-1][0] == seen[-1][1]


def test_a_failed_download_leaves_no_complete_checkpoint(server, tmp_path, monkeypatch):
    url, _, _ = server
    monkeypatch.delitem(FILES, "config.json")
    monkeypatch.setitem(FILES, "gone", None)  # breaks the HEAD request
    with pytest.raises(Exception):
        _download(url, tmp_path)
    assert not (tmp_path / "a/1/manifest.json").exists()
