"""Installing, removing and switching between OCR engines (OcrEngines)."""

import asyncio
import json

import pytest

from domain.exceptions.business_exceptions import EngineBusyException, UnknownEngineException
from domain.value_objects.ocr_engine_status import OcrEngineStatus
from infrastructure.exceptions import OCREngineException
from infrastructure.ocr import ocr_engines
from infrastructure.ocr.worker_package import PackageError
from infrastructure.ocr.ocr_engines import EngineSetup, OcrEngines, adopt_earlier_installation

running = set()


class Worker:
    """Stands in for WorkerOcrEngine; ``start`` waits for ``may_start``."""

    def __init__(self, name, folders):
        self.name, self.folders = name, folders
        self.may_start = asyncio.Event()
        self.may_start.set()
        self.may_read = asyncio.Event()
        self.may_read.set()
        self.error = None
        self.fails = False
        self.starts = 0
        self.state = "stopped"

    async def start(self):
        self.starts += 1
        self.state = "downloading"
        try:
            await self.may_start.wait()
        except asyncio.CancelledError:
            self.state = "stopped"
            raise
        if self.fails:
            self.error, self.state = PackageError("no connection", reason="network"), "stopped"
            return False
        for folder in self.folders:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "file").write_text("x")
        self.state = "ready"
        running.add(self.name)
        return True

    async def stop(self):
        self.state = "stopped"
        running.discard(self.name)

    def status(self):
        if self.state == "downloading":
            return OcrEngineStatus("downloading", download="models", progress=40)
        return OcrEngineStatus(self.state)

    async def process_page(self, path):
        assert running == {self.name}  # never both on the graphics card
        await self.may_read.wait()
        return self.name


def run(tmp_path, body, saved=None):
    async def main():
        running.clear()
        workers, setups = {}, []
        for id in ("accurate", "fast"):
            folders = (tmp_path / "worker" / id, tmp_path / "models" / id)
            workers[id] = Worker(id, folders)
            setups.append(EngineSetup(id, workers[id], 25, 75, id == "accurate", folders))
        settings = tmp_path / "worker" / "engines.json"
        if saved is not None:
            settings.parent.mkdir(parents=True, exist_ok=True)
            settings.write_text(saved if isinstance(saved, str) else json.dumps(saved))
        engines = OcrEngines(setups, settings)
        try:
            await asyncio.wait_for(body(engines, workers), 10)
        finally:
            await engines.stop()
        return settings.read_text() if settings.exists() else None

    written = asyncio.run(main())
    return json.loads(written) if written and written != saved else None


def states(engines):
    return {option.id: option.state for option in engines.overview().options}


async def settled(engines):
    while engines._installs:
        await asyncio.sleep(0)


BOTH = {"wanted": ["accurate", "fast"], "installed": ["accurate", "fast"], "selected": "fast"}


def test_nothing_is_downloaded_before_the_user_chooses(tmp_path):
    async def body(engines, workers):
        assert await engines.start() is False
        assert states(engines) == {"accurate": "absent", "fast": "absent"}
        assert engines.overview().selected is None and engines.select("fast") is None
        assert workers["accurate"].starts == workers["fast"].starts == 0
        with pytest.raises(OCREngineException, match="No OCR engine"):
            await engines.process_page("a.png")

    assert run(tmp_path, body) is None


def test_pages_wait_for_the_installation_and_progress_is_shown(tmp_path):
    async def body(engines, workers):
        workers["fast"].may_start.clear()
        await engines.install(["fast"])
        await asyncio.sleep(0.01)
        option = engines.overview().options[1]
        assert (option.state, option.progress) == ("installing", 55)  # 25 + 40% of 75
        assert engines.status().state == "downloading"
        page = asyncio.ensure_future(engines.process_page("a.png", engines.select("fast")))
        cancelled = asyncio.ensure_future(engines.process_page("b.png", "fast"))
        await asyncio.sleep(0.01)
        cancelled.cancel()  # a cancelled document does not stop the installation
        workers["fast"].may_start.set()
        assert await page == "fast"
        assert states(engines)["fast"] == "installed"

    assert run(tmp_path, body) == {"wanted": ["fast"], "installed": ["fast"], "selected": "fast"}


def test_installing_both_leaves_one_running(tmp_path):
    async def body(engines, workers):
        await engines.install(["accurate", "fast"])
        await settled(engines)
        assert states(engines) == {"accurate": "installed", "fast": "installed"}
        assert len(running) == 1
        assert engines.overview().selected == "accurate"  # recommended

    run(tmp_path, body)


def test_each_page_is_read_with_its_documents_engine(tmp_path):
    async def body(engines, workers):
        assert await engines.start() is True
        assert running == {"fast"}
        workers["fast"].may_read.clear()
        first = asyncio.ensure_future(engines.process_page("a.png", "fast"))
        second = asyncio.ensure_future(engines.process_page("b.png", "accurate"))
        await asyncio.sleep(0.01)
        assert running == {"fast"}  # the other engine waits for the page
        workers["fast"].may_read.set()
        assert await asyncio.gather(first, second) == ["fast", "accurate"]
        assert await engines.process_page("c.png", "fast") == "fast"
        # Documents from before there was a choice use the last one.
        assert await engines.process_page("d.png", None) == "fast"

    run(tmp_path, body, BOTH)


def test_a_cancelled_page_lets_the_other_engine_run(tmp_path):
    async def body(engines, workers):
        await engines.start()
        workers["fast"].may_read.clear()
        page = asyncio.ensure_future(engines.process_page("a.png", "fast"))
        await asyncio.sleep(0.01)
        page.cancel()
        assert await engines.process_page("b.png", "accurate") == "accurate"

    run(tmp_path, body, BOTH)


def test_removing_deletes_the_files_and_the_other_engine_takes_over(tmp_path):
    async def body(engines, workers):
        await engines.install(["accurate", "fast"])
        await settled(engines)
        workers["accurate"].may_read.clear()
        page = asyncio.ensure_future(engines.process_page("a.png", "accurate"))
        await asyncio.sleep(0.01)
        with pytest.raises(EngineBusyException):
            await engines.remove("accurate")
        workers["accurate"].may_read.set()
        await page
        await engines.remove("accurate")
        assert states(engines) == {"accurate": "absent", "fast": "installed"}
        assert sorted(p.name for p in (tmp_path / "models").iterdir()) == ["fast"]
        assert await engines.process_page("b.png", "accurate") == "fast"
        await engines.install(["accurate"])
        await settled(engines)
        assert states(engines)["accurate"] == "installed"

    run(tmp_path, body)


def test_removing_stops_an_installation(tmp_path):
    async def body(engines, workers):
        workers["fast"].may_start.clear()
        await engines.install(["fast"])
        await asyncio.sleep(0.01)
        await engines.remove("fast")
        assert states(engines)["fast"] == "absent"

    assert run(tmp_path, body)["wanted"] == []


def test_a_failed_installation_says_why_and_can_be_tried_again(tmp_path):
    async def body(engines, workers):
        workers["fast"].fails = True
        await engines.install(["fast"])
        await settled(engines)
        option = engines.overview().options[1]
        assert (option.state, option.error, option.error_detail) == (
            "failed", "network", "no connection"
        )
        with pytest.raises(OCREngineException, match="no connection"):
            await engines.process_page("a.png", "fast")
        workers["fast"].fails = False
        await engines.install(["fast"])
        assert await engines.process_page("a.png", "fast") == "fast"

    run(tmp_path, body)


def test_a_cut_off_installation_continues_on_the_next_start(tmp_path):
    async def body(engines, workers):
        assert await engines.start() is False
        await settled(engines)
        assert states(engines)["accurate"] == "installed"

    run(tmp_path, body, {"wanted": ["accurate"], "installed": [], "selected": None})


def test_damaged_settings_ask_again_and_unknown_engines_are_refused(tmp_path):
    async def body(engines, workers):
        assert states(engines) == {"accurate": "absent", "fast": "absent"}
        for call in (engines.install(["other"]), engines.remove("other")):
            with pytest.raises(UnknownEngineException):
                await call

    run(tmp_path, body, "{")


def test_files_still_in_use_are_deleted_a_little_later(tmp_path, monkeypatch):
    monkeypatch.setattr(ocr_engines, "DELETE_DELAY", 0)
    folder = tmp_path / "fast"
    folder.mkdir()
    replace, attempts = ocr_engines.os.replace, []

    def busy_at_first(source, target):
        attempts.append(source)
        if len(attempts) < 3:
            raise PermissionError("in use")
        replace(source, target)

    monkeypatch.setattr(ocr_engines.os, "replace", busy_at_first)
    ocr_engines._delete([folder, tmp_path / "missing"])
    assert list(tmp_path.iterdir()) == []


def test_an_installation_from_before_the_choice_is_kept(tmp_path):
    worker, models = tmp_path / "worker", tmp_path / "models"
    (worker / "surya-cpu-1").mkdir(parents=True)
    (worker / "surya-cpu-1/surya-worker.exe").write_text("x")
    (models / "text_recognition").mkdir(parents=True)
    settings = worker / "engines.json"

    adopt_earlier_installation(worker, models, settings)

    assert (worker / "accurate/surya-cpu-1/surya-worker.exe").exists()
    assert (models / "accurate/text_recognition").exists()
    assert json.loads(settings.read_text())["wanted"] == ["accurate"]
    before = settings.read_text()
    adopt_earlier_installation(worker, models, settings)
    assert settings.read_text() == before


def test_a_new_installation_has_nothing_to_adopt(tmp_path):
    adopt_earlier_installation(tmp_path / "worker", tmp_path / "models", tmp_path / "engines.json")
    assert list(tmp_path.iterdir()) == []


def test_progress_counts_the_package_and_the_models_as_one_download():
    setup = EngineSetup("fast", None, package_size=25, models_size=75)
    percent = [
        setup.percent_downloaded(OcrEngineStatus("downloading", download=what, progress=progress))
        for what, progress in (("engine", 0), ("engine", 100), ("models", 0), ("models", 100))
    ]
    assert percent == [0, 25, 25, 100]
    assert setup.percent_downloaded(OcrEngineStatus("starting")) is None


def test_an_engine_being_loaded_for_a_page_cannot_be_removed(tmp_path):
    async def body(engines, workers):
        await engines.start()
        workers["accurate"].may_start.clear()
        page = asyncio.ensure_future(engines.process_page("a.png", "accurate"))
        await asyncio.sleep(0.01)
        with pytest.raises(EngineBusyException):
            await engines.remove("accurate")
        workers["accurate"].may_start.set()
        assert await page == "accurate"

    run(tmp_path, body, BOTH)


def test_a_page_whose_engine_is_removed_while_it_waits_is_read_by_the_other(tmp_path):
    async def body(engines, workers):
        await engines.start()
        workers["fast"].may_read.clear()
        reading = asyncio.ensure_future(engines.process_page("a.png", "fast"))
        await asyncio.sleep(0.01)
        waiting = asyncio.ensure_future(engines.process_page("b.png", "accurate"))
        await asyncio.sleep(0.01)
        await engines.remove("accurate")
        workers["fast"].may_read.set()
        assert await asyncio.gather(reading, waiting) == ["fast", "fast"]

        workers["accurate"].may_start.clear()
        await engines.install(["accurate"])
        waiting = asyncio.ensure_future(engines.process_page("c.png", "accurate"))
        await asyncio.sleep(0.01)
        await engines.remove("accurate")
        assert await waiting == "fast"

    run(tmp_path, body, BOTH)


def test_an_engine_a_page_waits_for_is_not_loaded_twice(tmp_path):
    async def body(engines, workers):
        await engines.start()
        workers["accurate"].may_start.clear()
        await engines.install(["accurate"])
        page = asyncio.ensure_future(engines.process_page("a.png", "accurate"))
        await asyncio.sleep(0.01)
        workers["accurate"].may_start.set()
        assert await page == "accurate"
        assert workers["accurate"].starts == 1

    run(tmp_path, body, {"wanted": ["fast"], "installed": ["fast"], "selected": "fast"})
