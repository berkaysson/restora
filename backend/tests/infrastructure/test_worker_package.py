"""Installing the OCR worker package from a local HTTP server that supports ranges."""

import hashlib
import io
import re
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from infrastructure.ocr import worker_package
from infrastructure.ocr.worker_package import (
    PackageError,
    WorkerInstaller,
    WorkerPackage,
    choose_package,
    read_models_sizes,
    read_package_list,
)

ROCM = WorkerPackage("rocm-1", ("1002:7590",), 1, 1, "")
CPU = WorkerPackage("cpu-1", (), 1, 1, "")
CONTENT = {"surya-worker.exe": b"exe", "_internal/torch.dll": bytes(range(256)) * 12000}


#: As in workers/pack.py; Python 3.12 (venv-gpu) does not have it yet.
COMPRESSION = getattr(zipfile, "ZIP_ZSTANDARD", zipfile.ZIP_DEFLATED)


def _archive() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", COMPRESSION) as archive:
        for name, data in CONTENT.items():
            archive.writestr(name, data)
        archive.writestr("filler", bytes(3_000_000), zipfile.ZIP_STORED)
    return buffer.getvalue()


ARCHIVE = _archive()


class Server:
    def __init__(self):
        self.starts = []  # first byte of every request
        self.drops = 0  # how many requests break off half way
        self.data = ARCHIVE


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(worker_package, "RETRY_DELAY", 0)
    state = Server()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            match = re.match(r"bytes=(\d+)-", self.headers.get("Range", ""))
            start = int(match[1]) if match else 0
            state.starts.append(start)
            rest = state.data[start:]
            self.send_response(206 if match else 200)
            self.send_header("Content-Length", str(len(rest)))
            self.end_headers()
            if state.drops:
                state.drops -= 1
                rest = rest[: len(rest) // 2]
            self.wfile.write(rest)

        def log_message(self, *args):
            pass

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    state.url = f"http://127.0.0.1:{http.server_port}"
    yield state
    http.shutdown()
    http.server_close()


def _installer(server, folder, **changes):
    package = dict(
        id="surya-test-1",
        gpus=(),
        size=len(ARCHIVE),
        installed_size=4_000_000,
        sha256=hashlib.sha256(ARCHIVE).hexdigest(),
    )
    return WorkerInstaller(folder, server.url, WorkerPackage(**{**package, **changes}))


def _install(installer):
    seen = []
    return installer.install(lambda *progress: seen.append(progress)), seen


def test_the_package_for_the_graphics_card_is_chosen_else_the_general_one():
    assert choose_package([CPU, ROCM], ["1002:7590"]) is ROCM
    assert choose_package([ROCM, CPU], ["10de:2684"]) is CPU
    assert choose_package([ROCM, CPU], []) is CPU
    with pytest.raises(PackageError):
        choose_package([ROCM], [])


def test_the_published_list_has_a_package_for_any_machine():
    url, packages = read_package_list()
    assert url.startswith("https://")
    for engine in ("accurate", "fast"):
        assert choose_package([p for p in packages if p.engine == engine], []).gpus == ()
        assert read_models_sizes()[engine] > 0
    assert all(re.fullmatch(r"[0-9a-f]{64}", package.sha256) for package in packages)


def test_installs_once_and_removes_older_packages(server, tmp_path):
    (tmp_path / "surya-test-0").mkdir()
    (tmp_path / "surya-test-0/old.dll").write_bytes(b"old")
    (tmp_path / "surya-test-0.zip.part").write_bytes(b"old")

    exe, seen = _install(_installer(server, tmp_path))

    for name, data in CONTENT.items():
        assert (exe.parent / name).read_bytes() == data
    assert [path.name for path in tmp_path.iterdir()] == ["surya-test-1"]
    assert seen[-1] == (len(ARCHIVE), len(ARCHIVE))

    server.starts.clear()
    assert _install(_installer(server, tmp_path)) == (exe, [])
    assert server.starts == []  # works offline


def test_a_dropped_connection_continues_where_it_stopped(server, tmp_path):
    server.drops = 2
    exe, seen = _install(_installer(server, tmp_path))
    assert exe.exists()
    assert len(server.starts) == 3 and server.starts == sorted(set(server.starts))
    assert [done for done, _ in seen] == sorted(done for done, _ in seen)


def test_continues_a_download_from_an_earlier_run(server, tmp_path):
    (tmp_path / "surya-test-1.zip.part").write_bytes(ARCHIVE[:1_000_000])
    exe, _ = _install(_installer(server, tmp_path))
    assert exe.exists()
    assert server.starts == [1_000_000]


def test_a_damaged_package_is_not_installed_and_is_downloaded_again(server, tmp_path):
    server.data = ARCHIVE[:-1] + b"?"
    installer = _installer(server, tmp_path)
    with pytest.raises(PackageError, match="damaged"):
        _install(installer)
    assert list(tmp_path.iterdir()) == []

    server.data = ARCHIVE
    assert _install(installer)[0].exists()


def test_no_connection_and_no_space_are_package_errors(server, tmp_path, monkeypatch):
    monkeypatch.setattr(worker_package, "ATTEMPTS", 1)  # a refused connection takes 2 s
    with pytest.raises(PackageError, match="disk space"):
        _install(_installer(server, tmp_path, installed_size=10**18))
    installer = _installer(server, tmp_path)
    installer._url = "http://127.0.0.1:9/x.zip"
    with pytest.raises(PackageError, match="could not be downloaded") as error:
        _install(installer)
    assert error.value.reason == "network"


def test_cancelling_keeps_what_was_downloaded(server, tmp_path):
    installer = _installer(server, tmp_path)
    with pytest.raises(PackageError, match="cancelled"):
        installer.install(lambda done, total: installer.cancel())
    assert (tmp_path / "surya-test-1.zip.part").stat().st_size > 0
    assert _install(installer)[0].exists()
    assert server.starts[1] > 0


def test_the_disk_must_have_room_for_the_models_too(server, tmp_path):
    package = _installer(server, tmp_path)._package
    models = tmp_path / "models"
    installer = WorkerInstaller(tmp_path / "worker", server.url, package, models, 10**18)
    with pytest.raises(PackageError, match="disk space") as error:
        _install(installer)
    assert error.value.reason == "space"
    assert installer.models_problem() == "space"

    installer = WorkerInstaller(tmp_path / "worker", server.url, package, models, 1_000)
    _install(installer)
    assert installer.models_problem() == "network"
    (models / "text").mkdir(parents=True)
    (models / "text/model").write_bytes(bytes(1_000))
    assert installer.models_problem() is None
