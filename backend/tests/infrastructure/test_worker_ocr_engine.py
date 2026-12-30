"""WorkerOcrEngine against real child processes running the worker's protocol
loop with a fake OCR (fake_ocr_worker.py). No torch or GPU needed."""

import asyncio
import os
import sys
import time
from pathlib import Path

import pytest

from infrastructure.exceptions import OCREngineException
from domain.value_objects.ocr_capabilities import OcrCapabilities
from domain.value_objects.ocr_engine_status import OcrEngineStatus, OcrSetup
from infrastructure.ocr import worker_ocr_engine
from infrastructure.ocr.worker_ocr_engine import (
    WorkerOcrEngine,
    capabilities_from_worker,
    page_from_worker,
)
from infrastructure.ocr.worker_package import PackageError
from tests.fakes import FakeLogger

FAKE_WORKER = Path(__file__).with_name("fake_ocr_worker.py")


@pytest.fixture
def logger():
    return FakeLogger()


@pytest.fixture
def make_engine(tmp_path, logger):
    def make(init_fail=False, download=False, max_batch=1, **options):
        env = dict(
            os.environ, FAKE_OCR_MARKER=str(tmp_path / "marker"), FAKE_OCR_MAX_BATCH=str(max_batch)
        )
        if init_fail:
            env["FAKE_OCR_INIT_FAIL"] = "1"
        if download:
            env["FAKE_OCR_DOWNLOAD"] = "1"
        return WorkerOcrEngine(
            logger=logger, command=[sys.executable, str(FAKE_WORKER)], env=env, **options
        )

    return make


def run(engine, body):
    """Start the engine, run ``body(engine)``, always stop it."""

    async def main():
        await engine.start()
        try:
            return await body(engine)
        finally:
            await engine.stop()

    return asyncio.run(main())


def messages(logger):
    return [message for _, message in logger.messages]


def test_a_page_comes_back_as_domain_objects(make_engine, tmp_path):
    page = tmp_path / "page.png"

    async def body(engine):
        return await engine.process_page(str(page))

    image_path, result, layout = run(make_engine(), body)

    assert image_path == str(page)
    assert result.text == str(page)
    assert result.confidence == pytest.approx(0.7)
    assert (layout.width, layout.height, len(layout.lines)) == (100, 200, 2)


def test_relative_paths_are_sent_as_absolute(make_engine, tmp_path, monkeypatch):
    # The worker runs in workers/surya, not in the backend's directory.
    monkeypatch.chdir(tmp_path)

    async def body(engine):
        return await engine.process_page("page.png")

    image_path, result, _ = run(make_engine(), body)

    assert image_path == "page.png"
    assert result.text == str(tmp_path / "page.png")


def test_start_reports_the_device(make_engine, logger):
    engine = make_engine()

    async def body(engine):
        return engine.device

    assert run(engine, body) == "fake"
    assert any("OCR worker ready" in m for m in messages(logger))


def test_status_follows_the_worker(make_engine):
    engine = make_engine()
    before = engine.status()

    async def main():
        start = asyncio.create_task(engine.start())
        await asyncio.sleep(0)  # start() runs up to its first wait
        starting = engine.status()
        await start
        ready = engine.status()
        engine._worker.kill()
        while not engine._worker.exited:
            await asyncio.sleep(0.01)
        killed = engine.status()
        await engine.stop()
        return starting, ready, killed

    starting, ready, killed = asyncio.run(main())

    assert [s.state for s in (before, starting, ready, killed)] == [
        "stopped", "starting", "ready", "stopped",
    ]
    assert ready.device == "fake"
    assert killed.device is None  # no stale GPU name for a dead worker


def test_capabilities_come_from_the_worker(make_engine):
    async def body(engine):
        return await engine.capabilities()

    capabilities = run(make_engine(max_batch=3), body)

    assert capabilities == OcrCapabilities(
        engine="surya",
        engine_version=capabilities.engine_version,
        max_batch=3,
        device="fake",
        languages=None,
    )
    assert capabilities.pages_in_flight == 6


def test_capabilities_start_the_worker_if_needed(make_engine):
    engine = make_engine()

    async def main():
        try:
            capabilities = await engine.capabilities()
            return capabilities, engine._worker.pid
        finally:
            await engine.stop()

    capabilities, pid = asyncio.run(main())
    assert capabilities.device == "fake" and pid


def test_capabilities_fail_when_no_worker_can_start(make_engine):
    async def body(engine):
        with pytest.raises(OCREngineException):
            await engine.capabilities()

    run(make_engine(init_fail=True), body)


def test_a_page_error_fails_only_that_page(make_engine):
    async def body(engine):
        pid = engine._worker.pid
        with pytest.raises(OCREngineException, match="FileNotFoundError"):
            await engine.process_page("missing.png")
        await engine.process_page("ok.png")
        return pid, engine._worker.pid

    before, after = run(make_engine(), body)
    assert before == after


def test_pages_are_read_concurrently(make_engine):
    async def body(engine):
        start = asyncio.get_running_loop().time()
        results = await asyncio.gather(
            *(engine.process_page(f"slow-{i}.png") for i in range(3))
        )
        return results, asyncio.get_running_loop().time() - start

    results, elapsed = run(make_engine(), body)

    assert [Path(r[1].text).name for r in results] == ["slow-0.png", "slow-1.png", "slow-2.png"]
    assert elapsed < 2.5  # three 1 s pages overlapped


def test_a_crash_restarts_the_worker_and_retries_the_page(make_engine, logger):
    async def body(engine):
        pid = engine._worker.pid
        _, result, _ = await engine.process_page("crash-once.png")
        return pid, engine._worker.pid, result

    before, after, result = run(make_engine(), body)

    assert before != after
    assert Path(result.text).name == "crash-once.png"
    assert any("exited unexpectedly" in m for m in messages(logger))
    assert any("retrying the page" in m for m in messages(logger))


def test_a_page_that_crashes_every_worker_fails(make_engine):
    async def body(engine):
        with pytest.raises(OCREngineException, match="crashed twice"):
            await engine.process_page("crash.png")
        # the next page gets a fresh worker
        _, result, _ = await engine.process_page("ok.png")
        return result

    assert Path(run(make_engine(), body).text).name == "ok.png"


def test_restarts_are_rate_limited(make_engine):
    async def body(engine):
        with pytest.raises(OCREngineException, match="crashed twice"):
            await engine.process_page("crash.png")  # the retry is start 2
        with pytest.raises(OCREngineException, match="not starting it again"):
            await engine.process_page("ok.png")

    run(make_engine(max_starts=2), body)


def test_failed_model_load_is_reported_and_pages_fail(make_engine, logger):
    engine = make_engine(init_fail=True, max_starts=2)

    async def main():
        loaded = await engine.start()
        worker_after_start = engine._worker
        with pytest.raises(OCREngineException, match="could not be loaded"):
            await engine.process_page("ok.png")  # tries a second start
        with pytest.raises(OCREngineException, match="not starting it again"):
            await engine.process_page("ok.png")
        await engine.stop()
        return loaded, worker_after_start

    loaded, worker_after_start = asyncio.run(main())

    assert loaded is False
    assert worker_after_start is None  # the half-ready worker is not kept
    assert any("could not load the models" in m for m in messages(logger))


def test_a_cancelled_page_does_not_disturb_the_next(make_engine):
    async def body(engine):
        slow = asyncio.ensure_future(engine.process_page("slow.png"))
        await asyncio.sleep(0.3)
        slow.cancel()
        with pytest.raises(asyncio.CancelledError):
            await slow
        _, result, _ = await engine.process_page("ok.png")
        await asyncio.sleep(1.2)  # the slow answer arrives and is dropped
        _, again, _ = await engine.process_page("ok-2.png")
        return result, again

    result, again = run(make_engine(), body)
    assert Path(result.text).name == "ok.png"
    assert Path(again.text).name == "ok-2.png"


def test_a_hung_worker_is_killed_and_the_page_retried(make_engine, logger):
    engine = make_engine(health_interval=0.2, health_timeout=0.5)

    async def body(engine):
        pid = engine._worker.pid
        _, result, _ = await engine.process_page("freeze-once.png")
        return pid, engine._worker.pid, result

    before, after, result = run(engine, body)

    assert before != after
    assert Path(result.text).name == "freeze-once.png"
    assert any("health check" in m for m in messages(logger))


def test_stop_shuts_the_worker_down(make_engine):
    engine = make_engine()

    async def main():
        await engine.start()
        worker = engine._worker
        await engine.stop()
        with pytest.raises(OCREngineException, match="shutting down"):
            await engine.process_page("ok.png")
        return worker

    worker = asyncio.run(main())
    assert worker.exited and worker.returncode == 0


def test_worker_logs_reach_the_logger_but_progress_bars_do_not(make_engine, logger, capfd):
    async def body(engine):
        await engine.process_page("page.png")
        await asyncio.sleep(0.2)  # stderr is read on its own thread

    run(make_engine(), body)

    assert "Fake OCR: read page.png" in messages(logger)
    assert not any("progress" in m for m in messages(logger))
    assert "progress 100%" in capfd.readouterr().err


def test_page_from_worker_without_lines():
    result, layout = page_from_worker("", {"width": 1, "height": 1, "layout_blocks": [], "text_lines": []})
    assert result.confidence == 0.0
    assert layout.lines == []


def test_capabilities_from_worker_keeps_languages_as_a_tuple():
    capabilities = capabilities_from_worker(
        {"engine": "x", "engine_version": "1", "max_batch": 2, "device": None, "languages": ["tr", "en"]}
    )
    assert capabilities.languages == ("tr", "en")
    assert capabilities.pages_in_flight == 4


def _statuses_during_start(engine):
    """Every different status the engine has until ``start`` is over, and its result."""

    async def main():
        seen = []
        start = asyncio.ensure_future(engine.start())
        while not start.done():
            status = engine.status()
            if not seen or seen[-1] != status:
                seen.append(status)
            await asyncio.sleep(0.01)
        await engine.stop()
        return seen, start.result()

    return asyncio.run(main())


def test_status_shows_the_model_download(make_engine, monkeypatch):
    monkeypatch.setattr(worker_ocr_engine, "DOWNLOAD_POLL_INTERVAL", 0.05)
    seen, started = _statuses_during_start(make_engine(download=True))
    assert started
    assert OcrEngineStatus("downloading", download="models", progress=25) in seen
    states = [status.state for status in seen]
    if states[-1] == "ready":  # the last look can come just after the start
        states.pop()
    assert states[-1] == "starting"  # loading after the download


class NothingMissing:
    def missing(self):
        return None

    def cancel(self):
        pass


def test_the_worker_is_installed_first(make_engine, tmp_path):
    exe = tmp_path / "surya-worker.exe"

    class Installer(NothingMissing):
        def install(self, on_progress):
            on_progress(1, 2)
            time.sleep(0.1)
            return exe

    engine = make_engine(installer=Installer())
    seen, started = _statuses_during_start(engine)
    assert not started  # there is no such exe, so it was the installed one that was run
    assert engine._command == [str(exe)]
    assert OcrEngineStatus("downloading", download="engine", progress=50) in seen


def test_a_failed_install_is_reported(make_engine, logger):
    class Installer(NothingMissing):
        def install(self, on_progress):
            raise PackageError("no connection")

    _, started = _statuses_during_start(make_engine(installer=Installer()))
    assert not started
    assert any("no connection" in message for message in messages(logger))


SETUP = OcrSetup(total_bytes=400, done_bytes=0, disk_bytes=900, gpu=True)


class FirstStart:
    """An installer that has everything to download; ``results`` of each install()."""

    def __init__(self, exe=None, results=()):
        self.exe, self.results = exe, list(results)
        self.installs = 0
        self.left = SETUP

    def missing(self):
        return self.left

    def install(self, on_progress):
        self.installs += 1
        result = self.results.pop(0) if self.results else None
        if result:
            raise result
        on_progress(100, 100)
        self.left = None
        return self.exe

    def cancel(self):
        pass


async def _until(condition):
    for _ in range(1000):
        if condition():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("did not happen")


def test_nothing_is_downloaded_before_the_user_agrees(make_engine):
    installer = FirstStart()

    async def main():
        engine = make_engine(installer=installer)
        assert engine.status() == OcrEngineStatus("setup_required", setup=SETUP)
        start = asyncio.ensure_future(engine.start())
        await asyncio.sleep(0.1)
        assert not start.done() and installer.installs == 0
        with pytest.raises(OCREngineException, match="not been set up"):
            await engine.process_page("page.png")
        assert installer.installs == 0
        start.cancel()  # the app is closed
        await engine.stop()

    asyncio.run(main())


def test_setup_runs_once_approved_and_can_be_tried_again(make_engine, monkeypatch):
    monkeypatch.setattr(worker_ocr_engine, "DOWNLOAD_POLL_INTERVAL", 0.05)
    failures = [PackageError("no connection", reason="network")] * 5  # more than max_starts
    installer = FirstStart(results=failures)

    async def main():
        engine = make_engine(installer=installer, download=True)
        fake_worker = engine._command, engine._cwd
        install = engine._install

        async def install_fake():
            await install()
            engine._command, engine._cwd = fake_worker

        installer.exe = Path("surya-worker.exe")
        engine._install = install_fake
        start = asyncio.ensure_future(engine.start())
        for attempt in range(1, 6):
            engine.approve_setup()
            await _until(lambda: installer.installs == attempt and engine.status().setup.error)
            status = engine.status()
            assert status.state == "setup_required"
            assert (status.setup.error, status.setup.error_detail) == ("network", "no connection")
        engine.approve_setup()
        seen = []
        while not start.done():
            seen.append(engine.status())
            await asyncio.sleep(0.01)
        assert start.result()
        assert engine.status() == OcrEngineStatus("ready", "fake")
        await engine.stop()
        return seen

    seen = asyncio.run(main())
    # The fake worker has 1000 of 4000 bytes; the total is the setup's.
    downloading = [s for s in seen if s.download == "models"]
    assert downloading and all(s.setup.error is None for s in downloading)
    # The setup screen stays until OCR is ready.
    assert all(s.setup is not None for s in seen if s.state != "ready")


def test_missing_models_are_a_network_error(make_engine):
    async def main():
        installer = FirstStart()
        engine = make_engine(installer=installer, init_fail=True)
        command, cwd = engine._command, engine._cwd

        async def install():  # the worker is there, but not its models
            installer.left = OcrSetup(total_bytes=300, done_bytes=50, disk_bytes=250, gpu=True)
            engine._command, engine._cwd = command, cwd

        engine._install = install
        start = asyncio.ensure_future(engine.start())
        engine.approve_setup()
        await _until(lambda: engine.status().setup.error)
        setup = engine.status().setup
        assert (setup.error, setup.done_bytes, setup.total_bytes) == ("network", 150, 400)
        start.cancel()
        await engine.stop()

    asyncio.run(main())
