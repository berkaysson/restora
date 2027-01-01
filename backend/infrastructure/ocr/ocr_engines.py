"""The OCR engines the user can choose between (:class:`OcrEngines`).

Each engine is a :class:`WorkerOcrEngine` with its own worker program and its
own models folder. This class decides which of them runs:

- **One at a time.** Two engines would share the graphics card's memory. A page
  for the other engine waits until the pages being read are done; then the
  running worker is stopped and the other one started.
- **Installing** is starting the worker once: it downloads its program and its
  models. The engine in use goes on reading meanwhile. An installation that was
  cut off continues on the next start of the app.
- **Removing** deletes both folders.

What the user chose is kept in ``engines.json`` beside the worker folders.
"""

import asyncio
import json
import logging
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Coroutine, Dict, List, Optional, Sequence, Set, Tuple

from domain.exceptions.business_exceptions import EngineBusyException, UnknownEngineException
from domain.interfaces import ILogger, IOCREngines
from domain.value_objects.ocr_capabilities import OcrCapabilities
from domain.value_objects.ocr_engine_choice import OcrEngineOption, OcrEngineOverview
from domain.value_objects.ocr_engine_status import OcrEngineStatus
from domain.value_objects.ocr_result import LayoutData, OCRResult
from infrastructure.exceptions import OCREngineException
from infrastructure.ocr.worker_ocr_engine import WorkerOcrEngine

log = logging.getLogger(__name__)

#: Added to the name of a folder that is being deleted.
REMOVED = ".removed"

#: A stopped worker can hold its files for a moment; a virus scanner too.
DELETE_ATTEMPTS = 20
DELETE_DELAY = 0.5


@dataclass(frozen=True)
class EngineSetup:
    id: str
    worker: WorkerOcrEngine
    #: Bytes: the program's package, and the models.
    package_size: int = 0
    models_size: int = 0
    recommended: bool = False
    #: Everything the engine downloads. Empty: it is not ours to install or remove.
    folders: Tuple[Path, ...] = ()

    @property
    def download_size(self) -> int:
        return self.package_size + self.models_size

    def percent_downloaded(self, status: OcrEngineStatus) -> Optional[int]:
        """Of the package and the models together."""
        if status.progress is None:
            return None
        if status.download == "engine":
            done = self.package_size * status.progress
        else:
            done = self.package_size * 100 + self.models_size * status.progress
        return done // max(self.download_size, 1)


class OcrEngines(IOCREngines):
    def __init__(
        self,
        setups: Sequence[EngineSetup],
        settings: Optional[Path] = None,
        logger: Optional[ILogger] = None,
    ):
        """
        Args:
            settings: Where the user's choices are kept. None (development):
                every engine counts as installed.
        """
        self._setups: Dict[str, EngineSetup] = {setup.id: setup for setup in setups}
        self._settings = settings
        self._logger = logger
        #: Chosen by the user, and those of them that have worked once.
        self._wanted: Set[str] = set()
        self._installed: Set[str] = set()
        self._selected: Optional[str] = None
        self._errors: Dict[str, OCREngineException] = {}
        self._removing: Set[str] = set()
        self._installs: Dict[str, asyncio.Task] = {}
        #: Percent last seen of each; kept while it is unpacked or checked.
        self._progress: Dict[str, int] = {}
        #: The engine that may run, and how many pages it is reading.
        self._active: Optional[str] = None
        self._in_use = 0
        self._turn = asyncio.Condition()
        #: Pages waiting for an engine to be installed.
        self._waiting: Dict[str, int] = {}
        if settings is None:
            self._wanted = self._installed = set(self._setups)
        else:
            self._read_settings()

    # -- settings --------------------------------------------------------------

    def _read_settings(self) -> None:
        try:
            data = json.loads(self._settings.read_text(encoding="utf-8"))
            wanted, installed = set(data["wanted"]), set(data["installed"])
            selected = data.get("selected")
        except FileNotFoundError:
            return
        except (OSError, ValueError, KeyError, TypeError) as error:
            log.warning("%s cannot be read (%s); asking the user again", self._settings, error)
            return
        self._wanted = wanted & set(self._setups)
        self._installed = installed & self._wanted
        self._selected = selected if selected in self._wanted else None

    def _save_settings(self) -> None:
        if self._settings is None:
            return
        data = {
            "wanted": sorted(self._wanted),
            "installed": sorted(self._installed),
            "selected": self._selected,
        }
        try:
            self._settings.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._settings.with_name(self._settings.name + ".new")
            temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
            os.replace(temporary, self._settings)
        except OSError as error:  # the choice still holds until the app closes
            log.warning("%s cannot be written: %s", self._settings, error)

    def _setup(self, engine: str) -> EngineSetup:
        try:
            return self._setups[engine]
        except KeyError:
            raise UnknownEngineException(f"There is no OCR engine called {engine!r}") from None

    # -- choice ----------------------------------------------------------------

    def select(self, engine: Optional[str]) -> Optional[str]:
        chosen = self._choose(engine)
        if engine is not None and chosen == engine and engine != self._selected:
            self._selected = engine
            self._save_settings()
        return chosen

    def _choose(self, engine: Optional[str]) -> Optional[str]:
        """``engine`` if the user has it, else the best one that can read now."""
        if engine in self._wanted:
            return engine
        preferred = sorted(
            self._wanted,
            key=lambda id: (
                id not in self._installed,
                id != self._selected,
                not self._setups[id].recommended,
            ),
        )
        return preferred[0] if preferred else None

    def overview(self) -> OcrEngineOverview:
        return OcrEngineOverview(
            options=tuple(self._option(setup) for setup in self._setups.values()),
            selected=self._choose(self._selected if self._selected in self._installed else None),
        )

    def _option(self, setup: EngineSetup) -> OcrEngineOption:
        progress = None
        if setup.id in self._removing:
            state = "removing"
        elif setup.id in self._installs:
            state = "installing"
            percent = setup.percent_downloaded(setup.worker.status())
            if percent is not None:
                self._progress[setup.id] = percent
            progress = self._progress.get(setup.id)
        elif setup.id in self._installed:
            state = "installed"
        elif setup.id in self._wanted:
            state = "failed"
        else:
            state = "absent"
        error = self._errors.get(setup.id) if state == "failed" else None
        return OcrEngineOption(
            id=setup.id,
            state=state,
            download_size=setup.download_size,
            recommended=setup.recommended,
            removable=bool(setup.folders),
            progress=progress,
            error=error.reason if error else None,
            error_detail=str(error) if error else None,
        )

    # -- lifecycle -------------------------------------------------------------

    async def start(self) -> bool:
        """Continue cut off installations and start the engine used last.

        Returns whether an engine is ready. If none is installed yet, pages
        wait for the installation in :meth:`process_page`.
        """
        folders = [folder for setup in self._setups.values() for folder in setup.folders]
        await asyncio.to_thread(_delete_leftovers, folders)
        for engine in sorted(self._wanted - self._installed):
            self._start_install(engine)
        engine = self._choose(self._selected if self._selected in self._installed else None)
        if engine is None or engine not in self._installed:
            return False
        if not await self._take_turn(engine):
            return False
        try:
            return self._setups[engine].worker.status().state == "ready"
        finally:
            await self._end_turn()

    async def stop(self) -> None:
        installs = list(self._installs.values())
        for task in installs:
            task.cancel()
        await asyncio.gather(*(setup.worker.stop() for setup in self._setups.values()))
        await asyncio.gather(*installs, return_exceptions=True)

    async def capabilities(self) -> OcrCapabilities:
        if self._active is None:
            raise OCREngineException("No OCR engine is running")
        return await self._setups[self._active].worker.capabilities()

    def status(self) -> OcrEngineStatus:
        """Of the running engine, else of one that is being installed."""
        for engine in [self._active, *self._installs]:
            if engine is not None:
                status = self._setups[engine].worker.status()
                if status.state != "stopped":
                    return status
        return OcrEngineStatus("stopped")

    # -- reading ---------------------------------------------------------------

    async def process_page(
        self, image_path: str, engine: Optional[str] = None
    ) -> Tuple[str, OCRResult, LayoutData]:
        # An engine removed while the page waits for it: the other one reads the page.
        while True:
            chosen = self._choose(engine)
            if chosen is None:
                raise OCREngineException("No OCR engine is installed")
            installing = self._installs.get(chosen)
            if installing is not None:
                self._waiting[chosen] = self._waiting.get(chosen, 0) + 1
                try:
                    await asyncio.wait({installing})  # a cancelled page does not stop it
                finally:
                    self._waiting[chosen] -= 1
                if chosen not in self._wanted:
                    continue
            if chosen not in self._installed:
                detail = self._errors.get(chosen) or "The OCR engine could not be installed"
                raise OCREngineException(str(detail))
            if await self._take_turn(chosen):
                break
        try:
            return await self._setups[chosen].worker.process_page(image_path)
        finally:
            await self._end_turn()

    async def _take_turn(self, engine: str) -> bool:
        """Wait until ``engine`` may run, and have it running (if it can).

        Returns False if it was removed meanwhile.
        """
        async with self._turn:
            await self._turn.wait_for(lambda: self._active == engine or self._in_use == 0)
            if engine not in self._installed:
                return False
            self._in_use += 1  # before the start: it must not be removed meanwhile
            try:
                if self._active != engine:
                    previous, self._active = self._active, engine
                    if previous is not None:
                        await _finish(self._setups[previous].worker.stop())
                    # A failure is logged; the page then tries once more and reports it.
                    await self._setups[engine].worker.start()
            except BaseException:
                self._in_use -= 1
                raise
            return True

    async def _end_turn(self) -> None:
        # Not interrupted by the cancellation that may have ended the page.
        self._in_use -= 1
        await asyncio.shield(asyncio.ensure_future(self._wake()))

    async def _wake(self) -> None:
        async with self._turn:
            self._turn.notify_all()

    # -- installing and removing -----------------------------------------------

    async def install(self, engines: Sequence[str]) -> None:
        setups = [self._setup(engine) for engine in engines]
        for setup in setups:
            if setup.id in self._removing:
                raise EngineBusyException("The OCR engine is still being removed")
        for setup in setups:
            if setup.id not in self._installed and setup.id not in self._installs:
                self._wanted.add(setup.id)
                self._start_install(setup.id)
        self._save_settings()

    def _start_install(self, engine: str) -> None:
        self._errors.pop(engine, None)
        self._progress.pop(engine, None)
        task = asyncio.ensure_future(self._install(engine))
        self._installs[engine] = task
        task.add_done_callback(lambda _: self._installs.pop(engine, None))

    async def _install(self, engine: str) -> None:
        worker = self._setups[engine].worker
        if not await worker.start():
            self._errors[engine] = worker.error or OCREngineException(
                "The OCR engine could not be started"
            )
            await worker.stop()
            return
        self._installed.add(engine)
        self._save_settings()
        await self._log(f"System: OCR engine '{engine}' is installed.")
        async with self._turn:
            if self._active == engine:
                return
            if self._active is None or (self._waiting.get(engine) and not self._in_use):
                # It is running: the next page need not load it again.
                previous, self._active = self._active, engine
                if previous is not None:
                    await self._setups[previous].worker.stop()
            else:
                await worker.stop()

    async def remove(self, engine: str) -> None:
        setup = self._setup(engine)
        if not setup.folders:
            raise EngineBusyException("This OCR engine is part of the development setup")
        if engine in self._removing:
            return
        if self._active == engine and self._in_use:
            raise EngineBusyException("The OCR engine is reading a document")
        self._removing.add(engine)
        try:
            self._wanted.discard(engine)
            self._installed.discard(engine)
            self._errors.pop(engine, None)
            if self._selected == engine:
                self._selected = None
            self._save_settings()
            installing = self._installs.get(engine)
            if installing is not None:
                installing.cancel()
            async with self._turn:
                await setup.worker.stop()
                if self._active == engine:
                    self._active = None
            if installing is not None:
                await asyncio.gather(installing, return_exceptions=True)
            await asyncio.to_thread(_delete, setup.folders)
        finally:
            self._removing.discard(engine)
        await self._log(f"System: OCR engine '{engine}' was removed.")

    async def _log(self, message: str) -> None:
        log.info(message)
        if self._logger is not None:
            await self._logger.log(message, "system")


async def _finish(work: Coroutine) -> None:
    """Await ``work`` to its end even if the waiting page is cancelled."""
    task = asyncio.ensure_future(work)
    try:
        await asyncio.shield(task)
    except asyncio.CancelledError:
        await task
        raise


def _retry(action: Callable[[], None]) -> None:
    for attempt in range(1, DELETE_ATTEMPTS + 1):
        try:
            return action()
        except FileNotFoundError:
            return
        except OSError as error:
            if attempt == DELETE_ATTEMPTS:
                raise OCREngineException(f"The OCR engine could not be deleted: {error}") from error
            time.sleep(DELETE_DELAY)


def _delete(folders: Sequence[Path]) -> None:
    """Delete the folders. Renamed first: a half deleted one must not look complete."""
    for folder in folders:
        removed = folder.with_name(folder.name + REMOVED)
        shutil.rmtree(removed, ignore_errors=True)
        _retry(lambda: os.replace(folder, removed))
        _retry(lambda: shutil.rmtree(removed))


def _delete_leftovers(folders: Sequence[Path]) -> None:
    for folder in folders:
        shutil.rmtree(folder.with_name(folder.name + REMOVED), ignore_errors=True)


def adopt_earlier_installation(worker: Path, models: Path, settings: Path) -> None:
    """Keep what a version with Surya only has downloaded (``worker/surya-*``).

    Its files move into the folders of the "accurate" engine.
    """
    if settings.exists() or not worker.is_dir():
        return
    packages: List[Path] = [path for path in worker.iterdir() if path.name.startswith("surya-")]
    if not packages:
        return
    weights = [p for p in models.iterdir() if p.name not in ("accurate", "fast")] if models.is_dir() else []
    try:
        for paths, target in ((packages, worker / "accurate"), (weights, models / "accurate")):
            target.mkdir(parents=True, exist_ok=True)
            for path in paths:
                os.replace(path, target / path.name)
        settings.write_text(
            json.dumps({"wanted": ["accurate"], "installed": [], "selected": "accurate"}), encoding="utf-8"
        )
    except OSError as error:
        log.warning("The earlier OCR installation cannot be used: %s", error)
