"""OCR through the Surya worker process (``contracts/ocr-worker.v1.json``).

The backend never imports torch or Surya. It starts ``python -m restora_surya``
as a child process and talks JSON-RPC 2.0 to it over stdin/stdout, one JSON
object per line. Every page is its own ``recognize_batch`` request; several
can be in flight at once and the worker's batcher decides how they share the
GPU.

- **Start:** :meth:`WorkerOcrEngine.start` launches the worker, sends
  ``initialize`` (loads the models, takes seconds) and asks ``capabilities``
  (batch limit, device), which the host sizes its queue by.
- **Setup:** with an ``installer`` whose downloads are missing, ``start`` waits
  for :meth:`WorkerOcrEngine.approve_setup` and, after a failure, for the next
  one. Pages wait in the queue until then.
- **Crash:** when the worker exits, every request in flight fails with
  :class:`WorkerCrashed`. The page is retried once on a fresh worker; a page
  that crashes that one too fails. Restarts are rate limited so a broken
  setup does not loop forever.
- **Hang:** a background task asks ``health`` every ``health_interval``
  seconds. No answer within ``health_timeout`` → the worker is killed, which
  turns into the crash path above.
- **Cancel:** a cancelled page stops waiting and its answer is dropped when
  it arrives. The protocol has no cancel; the worker finishes that page.
- **Logs:** the worker logs to stderr. Its log records go to the backend
  logger (the UI log panel); anything else (progress bars, tracebacks) goes
  to the backend's own stderr, as it did when OCR ran in-process.

Pipes are read on threads, not with asyncio subprocesses, so this works on
any event loop (a selector loop on Windows has no subprocess support).
"""

import asyncio
import itertools
import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import replace
from pathlib import Path
from typing import Callable, Dict, Optional, Sequence, Tuple

from domain.interfaces import ILogger, IOCREngine
from domain.value_objects.ocr_capabilities import OcrCapabilities
from domain.value_objects.ocr_engine_status import OcrEngineStatus, OcrSetup
from domain.value_objects.ocr_result import LayoutData, OCRResult, average_line_confidence
from infrastructure.exceptions import OCREngineException
from infrastructure.ocr.worker_package import WorkerInstaller

log = logging.getLogger(__name__)

#: Repo layout: backend/infrastructure/ocr/ → workers/surya
DEFAULT_WORKER_DIR = Path(__file__).resolve().parents[3] / "workers" / "surya"

#: Interpreter for the worker; it needs Surya and torch (see workers/surya/README.md).
PYTHON_ENV = "RESTORA_OCR_WORKER_PYTHON"

#: Packaged worker (surya-worker.exe) to run instead of the Python package.
EXE_ENV = "RESTORA_OCR_WORKER_EXE"

#: Seconds between looks at the model download while the worker starts.
DOWNLOAD_POLL_INTERVAL = 1.0


class WorkerCrashed(OCREngineException):
    """The worker process went away (or could not be started)."""


class WorkerError(OCREngineException):
    """The worker answered a request with a JSON-RPC error."""

    def __init__(self, code: int, message: str):
        super().__init__(f"{message} (code {code})")
        self.code = code


def capabilities_from_worker(result: dict) -> OcrCapabilities:
    """Turn a worker ``capabilities`` result into the domain object."""
    languages = result.get("languages")
    return OcrCapabilities(
        engine=result["engine"],
        engine_version=result.get("engine_version"),
        max_batch=result["max_batch"],
        device=result.get("device"),
        languages=tuple(languages) if languages is not None else None,
    )


def page_from_worker(text: str, layout: dict) -> Tuple[OCRResult, LayoutData]:
    """Turn a worker page result into domain objects."""
    lines = layout.get("text_lines", [])
    # Page confidence = mean of Surya's line confidences. The engine does not
    # know the processing time; ProcessPageUseCase measures and fills it in.
    result = OCRResult(text=text, confidence=average_line_confidence(lines), processing_time=0.0)
    layout_data = LayoutData(
        width=layout.get("width", 0),
        height=layout.get("height", 0),
        blocks=layout.get("layout_blocks", []),
        lines=lines,
    )
    return result, layout_data


# "2026-12-15 10:00:00,123 INFO restora_surya.ocr: message" (worker's logging format)
_LOG_RECORD = re.compile(
    r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ (DEBUG|INFO|WARNING|ERROR|CRITICAL) \S+: (.*)$"
)


class WorkerProcess:
    """One running worker and its JSON-RPC connection."""

    def __init__(
        self,
        command: Sequence[str],
        cwd: Path,
        env: Dict[str, str],
        on_stderr: Callable[[str], None],
        on_exit: Callable[["WorkerProcess", Optional[int]], None],
    ):
        """
        Args:
            on_stderr: Called on the event loop with each stderr line.
            on_exit: Called on the event loop once the worker has exited.
        """
        self._command = list(command)
        self._cwd = cwd
        self._env = env
        self._on_stderr = on_stderr
        self._on_exit = on_exit
        self._ids = itertools.count(1)
        self._pending: Dict[int, asyncio.Future] = {}
        self._write_lock = threading.Lock()
        self._process: Optional[subprocess.Popen] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self.exited = False
        self.returncode: Optional[int] = None

    @property
    def pid(self) -> Optional[int]:
        return self._process.pid if self._process else None

    def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        try:
            self._process = subprocess.Popen(
                self._command,
                cwd=self._cwd,
                env=self._env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as error:
            self.exited = True
            raise WorkerCrashed(f"OCR worker could not be started: {error}") from error
        threading.Thread(target=self._read_stdout, name="ocr-worker-stdout", daemon=True).start()
        threading.Thread(target=self._read_stderr, name="ocr-worker-stderr", daemon=True).start()

    # -- pipe threads ---------------------------------------------------------

    def _to_loop(self, callback, *args) -> None:
        try:
            self._loop.call_soon_threadsafe(callback, *args)
        except RuntimeError:  # the event loop is closed: nobody is waiting
            pass

    def _read_stdout(self) -> None:
        for line in iter(self._process.stdout.readline, b""):
            self._to_loop(self._on_line, line)
        code = self._process.wait()
        self._to_loop(self._exited, code)

    def _read_stderr(self) -> None:
        for raw in iter(self._process.stderr.readline, b""):
            # tqdm redraws with \r; only the last state is worth showing
            line = raw.decode("utf-8", "replace").rstrip("\r\n").rsplit("\r", 1)[-1]
            if line.strip():
                self._to_loop(self._on_stderr, line)

    # -- event loop side ------------------------------------------------------

    def _on_line(self, line: bytes) -> None:
        try:
            message = json.loads(line)
            request_id = message["id"]
        except (ValueError, KeyError, TypeError):
            log.warning("OCR worker wrote a line that is not a response: %r", line[:200])
            return
        future = self._pending.get(request_id)
        if future is None or future.done():
            return  # answer to a request that was cancelled or timed out
        if "error" in message:
            error = message["error"] or {}
            future.set_exception(WorkerError(error.get("code", 0), error.get("message", "")))
        else:
            future.set_result(message.get("result"))

    def _exited(self, code: Optional[int]) -> None:
        self.exited = True
        self.returncode = code
        for future in self._pending.values():
            if not future.done():
                future.set_exception(WorkerCrashed(f"OCR worker exited (code {code})"))
        self._pending.clear()
        self._on_exit(self, code)

    async def call(self, method: str, params: Optional[dict] = None, timeout: Optional[float] = None):
        """Send one request and wait for its result.

        Raises:
            WorkerCrashed: The worker is gone or exits before answering.
            WorkerError: The worker answered with an error.
            asyncio.TimeoutError: No answer within ``timeout`` seconds.
        """
        if self.exited:
            raise WorkerCrashed(f"OCR worker is not running (exit code {self.returncode})")
        request_id = next(self._ids)
        future = asyncio.get_running_loop().create_future()
        self._pending[request_id] = future
        request = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}
        try:
            try:
                with self._write_lock:
                    self._process.stdin.write(json.dumps(request).encode("utf-8") + b"\n")
                    self._process.stdin.flush()
            except OSError as error:  # broken pipe: it has died, the exit is on its way
                raise WorkerCrashed(f"OCR worker is not reachable: {error}") from error
            return await asyncio.wait_for(future, timeout)
        finally:
            self._pending.pop(request_id, None)

    def kill(self) -> None:
        if self._process and self._process.poll() is None:
            self._process.kill()

    async def stop(self, timeout: float = 2.0) -> None:
        """Ask the worker to exit; kill it if it is busy.

        Nobody waits for its pages any more (they are read again on the next
        start), and the first GPU call can block it for ten seconds.
        """
        if self._process is None:
            return
        if not self.exited:
            try:
                await self.call("shutdown", timeout=timeout)
            except Exception:
                pass
        try:
            await asyncio.to_thread(self._process.wait, timeout)
        except subprocess.TimeoutExpired:
            log.warning("OCR worker did not exit in %.0f s; killing it", timeout)
            self.kill()
            await asyncio.to_thread(self._process.wait)
        for pipe in (self._process.stdin, self._process.stdout, self._process.stderr):
            try:
                pipe.close()
            except OSError:
                pass


class WorkerOcrEngine(IOCREngine):
    """IOCREngine backed by the Surya worker process."""

    def __init__(
        self,
        logger: Optional[ILogger] = None,
        installer: Optional[WorkerInstaller] = None,
        command: Optional[Sequence[str]] = None,
        cwd: Optional[Path] = None,
        env: Optional[Dict[str, str]] = None,
        health_interval: float = 30.0,
        health_timeout: float = 60.0,
        max_starts: int = 4,
        start_window: float = 300.0,
    ):
        """
        Args:
            logger: Receives the worker's log records and lifecycle messages.
            installer: Provides the packaged worker, downloading it if needed;
                instead of ``command``.
            command, cwd: How to start the worker. Default: the packaged
                worker ``RESTORA_OCR_WORKER_EXE`` if set, else
                ``<python> -m restora_surya`` in ``workers/surya``, where
                ``<python>`` is ``RESTORA_OCR_WORKER_PYTHON`` or this interpreter.
            env: Worker environment; default the backend's.
            health_interval, health_timeout: Hang detection, in seconds.
                A first page of a new shape can keep the GPU busy for a long
                time, but the worker answers ``health`` while it waits.
            max_starts, start_window: At most ``max_starts`` worker starts
                (the first included) within ``start_window`` seconds.
        """
        self._logger = logger
        self._installer = installer
        exe = os.environ.get(EXE_ENV)
        python = os.environ.get(PYTHON_ENV) or sys.executable
        if command:
            self._command = list(command)
        elif exe:
            self._command = [exe]
            cwd = cwd or Path(exe).parent
        else:
            self._command = [python, "-m", "restora_surya"]
        self._cwd = Path(cwd) if cwd else DEFAULT_WORKER_DIR
        self._env = dict(env if env is not None else os.environ)
        # Worker output is UTF-8 whatever the Windows code page is.
        self._env.setdefault("PYTHONIOENCODING", "utf-8")
        self._env.setdefault("PYTHONUNBUFFERED", "1")
        self._health_interval = health_interval
        self._health_timeout = health_timeout
        self._max_starts = max_starts
        self._start_window = start_window
        self._starts: deque = deque()
        self._worker: Optional[WorkerProcess] = None
        self._ready = False  # current worker has its models loaded
        self._starting: Optional[asyncio.Task] = None
        self._monitor: Optional[asyncio.Task] = None
        self._stopping = False
        self._capabilities: Optional[OcrCapabilities] = None
        #: What is being downloaded and how far it is, in percent.
        self._download: Optional[Tuple[str, int]] = None
        #: What the user has to agree to first; None once OCR has been set up.
        self._setup: Optional[OcrSetup] = installer.missing() if installer else None
        self._setup_approved = asyncio.Event()
        self._setting_up = False

    # -- lifecycle -------------------------------------------------------------

    async def start(self) -> bool:
        """Start the worker and load the models. Returns whether they loaded.

        If something has to be downloaded for that, it first waits for the user.

        A failure is logged, not raised: the backend still serves documents,
        and pages fail until a later attempt succeeds.
        """
        self._stopping = False
        try:
            if self._setup is not None:
                await self._set_up()
            else:
                await self._ensure_worker()
        except OCREngineException:
            return False
        finally:
            if self._monitor is None:
                self._monitor = asyncio.create_task(self._watch_health())
        return True

    def approve_setup(self) -> None:
        if self._setup is not None and not self._setting_up:
            self._setup_approved.set()

    async def _set_up(self) -> None:
        """Download and start OCR whenever the user says so, until it has worked."""
        while self._setup is not None:
            await self._setup_approved.wait()
            self._setup_approved.clear()
            self._starts.clear()  # the user decides how often, not the restart limit
            self._setup = replace(self._setup, error=None, error_detail=None)
            self._setting_up = True
            try:
                await self._ensure_worker()
                self._setup = None
            except OCREngineException as error:
                self._setup = self._failed_setup(error)
            finally:
                self._setting_up = False

    def _failed_setup(self, error: OCREngineException) -> OcrSetup:
        missing = self._installer.missing()
        reason = error.reason
        if isinstance(error, WorkerError) and missing is not None:
            reason = "network"  # the worker only says that it has no models
        left = missing.total_bytes - missing.done_bytes if missing else 0
        return replace(
            self._setup,
            # The total stays, so that the progress does not jump.
            done_bytes=self._setup.total_bytes - left,
            disk_bytes=missing.disk_bytes if missing else 0,
            error=reason,
            error_detail=str(error),
        )

    async def stop(self) -> None:
        self._stopping = True
        if self._installer is not None:
            self._installer.cancel()
        for task in (self._monitor, self._starting):
            if task is not None:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        self._monitor = None
        worker, self._worker, self._ready = self._worker, None, False
        if worker is not None:
            await worker.stop()
            await self._log("System: OCR worker stopped.", "system")

    async def _ensure_worker(self) -> WorkerProcess:
        """The running, initialized worker; starts one if there is none.

        Pages that arrive while a worker is starting share that start. It runs
        in its own task, so a page cancelled meanwhile does not abort it.
        """
        while True:
            worker = self._worker
            if worker is not None and not worker.exited and self._ready:
                return worker
            if self._stopping:
                raise OCREngineException("OCR engine is shutting down")
            if self._setup is not None and not self._setting_up:
                raise OCREngineException("OCR has not been set up yet")
            if self._starting is None:
                self._starting = asyncio.ensure_future(self._start_worker())
                self._starting.add_done_callback(self._start_finished)
            await asyncio.shield(self._starting)

    def _start_finished(self, task: asyncio.Task) -> None:
        self._starting = None
        if not task.cancelled():
            task.exception()  # retrieved here too, in case every waiter was cancelled

    async def _start_worker(self) -> None:
        now = time.monotonic()
        while self._starts and now - self._starts[0] > self._start_window:
            self._starts.popleft()
        if len(self._starts) >= self._max_starts:
            raise OCREngineException(
                f"OCR worker started {len(self._starts)} times in the last "
                f"{self._start_window / 60:.0f} min; not starting it again yet"
            )
        self._starts.append(now)

        if self._installer is not None:
            await self._install()
        worker = WorkerProcess(
            self._command, self._cwd, self._env, self._forward_stderr, self._worker_exited
        )
        self._worker, self._ready = worker, False
        await self._log("System: Starting OCR worker and loading models...", "system")
        started = time.perf_counter()
        try:
            worker.start()
            await self._load_models(worker)
            capabilities = capabilities_from_worker(await worker.call("capabilities"))
        except BaseException as error:
            # No half-ready worker stays around (it would hold GPU memory).
            self._worker = None
            worker.kill()
            if isinstance(error, OCREngineException):
                await self._log(
                    f"System Error: OCR worker could not load the models: {error}", "system"
                )
            raise
        self._ready = True
        self._capabilities = capabilities
        await self._log(
            f"System: OCR worker ready in {time.perf_counter() - started:.1f} s "
            f"(pid {worker.pid}, {self.device or 'unknown device'}).",
            "system",
        )

    async def _install(self) -> None:
        """Get the packaged worker in place and use it."""
        loop = asyncio.get_running_loop()

        def on_progress(done: int, total: int) -> None:  # on the installing thread
            loop.call_soon_threadsafe(self._set_download, "engine", done, total)

        try:
            exe = await asyncio.to_thread(self._installer.install, on_progress)
        except OCREngineException as error:
            await self._log(f"System Error: {error}", "system")
            raise
        finally:
            self._download = None
        self._command, self._cwd = [str(exe)], exe.parent

    async def _load_models(self, worker: WorkerProcess) -> None:
        """Run ``initialize``; meanwhile ask how far a download of the models is."""
        loading = asyncio.ensure_future(worker.call("initialize"))
        try:
            while not (await asyncio.wait({loading}, timeout=DOWNLOAD_POLL_INTERVAL))[0]:
                try:
                    health = await worker.call("health", timeout=DOWNLOAD_POLL_INTERVAL)
                except (asyncio.TimeoutError, WorkerError):
                    continue  # importing torch keeps the worker busy
                except WorkerCrashed:
                    break  # initialize fails the same way
                if download := health.get("model_download"):
                    self._set_download("models", download["done"], download["total"])
                else:
                    self._download = None
            await loading
        finally:
            loading.cancel()
            self._download = None

    def _set_download(self, what: str, done: int, total: int) -> None:
        self._download = (what, 100 * done // max(total, 1))
        if self._setup is not None:
            # The models come last, so everything before them is there.
            before = self._setup.total_bytes - total if what == "models" else 0
            self._setup = replace(self._setup, done_bytes=max(before + done, 0))

    def _worker_exited(self, worker: WorkerProcess, code: Optional[int]) -> None:
        # A worker we killed after a failed start, or during shutdown, is expected to go.
        if worker is self._worker and not self._stopping:
            # Not awaited: we are in a plain callback. The next page restarts it.
            asyncio.ensure_future(
                self._log(f"System Error: OCR worker exited unexpectedly (code {code}).", "system")
            )

    async def _watch_health(self) -> None:
        while True:
            await asyncio.sleep(self._health_interval)
            worker = self._worker
            if worker is None or worker.exited or not self._ready:
                continue
            try:
                await worker.call("health", timeout=self._health_timeout)
            except asyncio.TimeoutError:
                await self._log(
                    f"System Error: OCR worker did not answer a health check in "
                    f"{self._health_timeout:.0f} s; restarting it.",
                    "system",
                )
                worker.kill()  # pages in flight fail over to a new worker
            except OCREngineException:
                pass  # it has exited: the exit callback logs it

    @property
    def device(self) -> Optional[str]:
        return self._capabilities.device if self._capabilities else None

    async def capabilities(self) -> OcrCapabilities:
        """What the running worker reported; starts it if it has not run yet.

        Raises:
            OCREngineException: No worker could be started.
        """
        if self._capabilities is None:
            await self._ensure_worker()
        return self._capabilities

    def status(self) -> OcrEngineStatus:
        if self._ready and self._worker is not None and not self._worker.exited:
            return OcrEngineStatus("ready", self.device)
        if self._setup is not None and not self._setting_up:
            return OcrEngineStatus("setup_required", setup=self._setup)
        if self._starting is not None:
            if self._download is not None:
                what, progress = self._download
                return OcrEngineStatus("downloading", download=what, progress=progress, setup=self._setup)
            return OcrEngineStatus("starting", setup=self._setup)
        return OcrEngineStatus("stopped", setup=self._setup)

    # -- OCR -------------------------------------------------------------------

    async def process_page(self, image_path: str) -> Tuple[str, OCRResult, LayoutData]:
        # The worker runs in another directory.
        path = os.path.abspath(image_path)
        for attempt in (1, 2):
            worker = await self._ensure_worker()
            try:
                result = await worker.call("recognize_batch", {"images": [path]})
                break
            except WorkerCrashed as error:
                if attempt == 2:
                    raise OCREngineException(
                        f"OCR worker crashed twice while reading this page: {error}"
                    ) from error
                await self._log(f"OCR worker crashed ({error}); retrying the page on a new worker.")
            except WorkerError as error:
                raise OCREngineException(f"OCR worker error: {error}") from error

        page = result["pages"][0]
        if "error" in page:
            raise OCREngineException(f"OCR processing failed: {page['error']}")
        ocr_result, layout_data = page_from_worker(page["text"], page["layout"])
        return image_path, ocr_result, layout_data

    # -- logging ---------------------------------------------------------------

    def _forward_stderr(self, line: str) -> None:
        record = _LOG_RECORD.match(line)
        if record is None:
            # Progress bars, tracebacks, library warnings: console only, as before.
            print(line, file=sys.stderr)
            return
        level, message = record.groups()
        if level == "DEBUG":
            return
        if level != "INFO":
            message = f"OCR worker {level}: {message}"
        asyncio.ensure_future(self._log(message))

    async def _log(self, message: str, source: str = "backend") -> None:
        log.info(message)
        if self._logger is not None:
            try:
                await self._logger.log(message, source)
            except Exception:
                log.exception("Could not forward an OCR worker log")
