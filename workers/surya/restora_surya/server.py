"""JSON-RPC 2.0 over stdio for the OCR worker (``contracts/ocr-worker.v1.json``).

Transport: one JSON object per line, UTF-8, on stdin (requests) and stdout
(responses). Nothing else is ever written to stdout: the entry point points
``sys.stdout`` at stderr, so library prints and logs end up there.

Every request is handled in its own task, so several ``recognize_batch``
calls can be in flight at once; the OCR batcher then decides how pages share
the GPU. Responses are written as each request finishes and are matched to
requests by ``id``.

Methods: ``capabilities``, ``initialize``, ``recognize_batch``, ``health``,
``shutdown``. End of stdin means the parent has gone away: the worker stops
without waiting for work in flight.

``workers/onnx`` runs the same loop with its own models and ocr modules.
"""

import asyncio
import json
import logging
import threading
import time
from typing import Any, BinaryIO, Callable, Dict, Optional

from . import PROTOCOL
from . import models as default_models
from . import ocr as default_ocr

log = logging.getLogger(__name__)

# JSON-RPC 2.0 error codes, plus the worker's own (-32000..-32099).
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
NOT_INITIALIZED = -32001
MODEL_LOAD_FAILED = -32002


class RpcError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _engine_version() -> Optional[str]:
    try:
        from importlib.metadata import version

        return version("surya-ocr")
    except Exception:
        return None


def _device() -> Optional[str]:
    """Device the loaded model is on; only asked once the models are loaded.

    Read from the model, not from what torch finds: TORCH_DEVICE can put the
    models on the CPU of a machine that has a GPU.
    """
    try:
        from . import models

        device = models.foundation_predictor.model.device
        if device.type == "cuda":
            import torch

            return f"cuda: {torch.cuda.get_device_name(device)}"
        return device.type
    except Exception:
        return None


class WorkerServer:
    def __init__(
        self,
        write: Callable[[bytes], None],
        models=default_models,
        ocr=default_ocr,
        device: Callable[[], Optional[str]] = _device,
        engine: str = "surya",
        engine_version: Callable[[], Optional[str]] = _engine_version,
    ):
        """
        Args:
            write: Writes one encoded response line (including the newline).
            models, ocr, device, engine, engine_version: What reads the pages;
                another worker or a test passes its own.
        """
        self._write = write
        self._models = models
        self._ocr = ocr
        self._device = device
        self._engine = engine
        self._engine_version = engine_version
        self._tasks: set = set()
        self._warm_up_task: Optional[asyncio.Task] = None
        self.stopping = asyncio.Event()

    # -- transport -----------------------------------------------------------

    def handle_line(self, line: bytes) -> None:
        """Parse one request line and start handling it in its own task."""
        if not line.strip():
            return
        try:
            request = json.loads(line)
        except (ValueError, UnicodeDecodeError) as error:
            self._send_error(None, PARSE_ERROR, f"Parse error: {error}")
            return
        task = asyncio.ensure_future(self._handle(request))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def drain(self) -> None:
        """Wait for every request in flight to answer."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)

    def cancel_all(self) -> None:
        for task in list(self._tasks):
            task.cancel()

    def _send(self, message: Dict[str, Any]) -> None:
        self._write(json.dumps(message, ensure_ascii=False).encode("utf-8") + b"\n")

    def _send_error(self, request_id, code: int, message: str) -> None:
        self._send({"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}})

    async def _handle(self, request: Any) -> None:
        raw_id = request.get("id") if isinstance(request, dict) else None
        valid_id = isinstance(raw_id, (int, str)) and not isinstance(raw_id, bool)
        # An id we cannot echo back is answered with null, as JSON-RPC asks.
        request_id = raw_id if valid_id else None
        try:
            if (
                not isinstance(request, dict)
                or request.get("jsonrpc") != "2.0"
                or not isinstance(request.get("method"), str)
                or not valid_id
            ):
                raise RpcError(INVALID_REQUEST, "Invalid request: need jsonrpc '2.0', an id and a method")
            params = request.get("params", {})
            if not isinstance(params, dict):
                raise RpcError(INVALID_PARAMS, "params must be an object")
            handler = self._methods().get(request["method"])
            if handler is None:
                raise RpcError(METHOD_NOT_FOUND, f"Method not found: {request['method']}")
            result = await handler(params)
            self._send({"jsonrpc": "2.0", "id": request_id, "result": result})
        except RpcError as error:
            self._send_error(request_id, error.code, error.message)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # never let one request kill the worker
            log.exception("Request failed")
            self._send_error(request_id, INTERNAL_ERROR, f"Internal error: {error}")

    # -- methods -------------------------------------------------------------

    def _methods(self):
        return {
            "capabilities": self.capabilities,
            "initialize": self.initialize,
            "recognize_batch": self.recognize_batch,
            "health": self.health,
            "shutdown": self.shutdown,
        }

    async def capabilities(self, params: dict) -> dict:
        loaded = self._models.models_loaded()
        return {
            "protocol": PROTOCOL,
            "engine": self._engine,
            "engine_version": self._engine_version(),
            "max_batch": self._ocr.OCR_BATCH_SIZE,
            # No engine takes a language list yet.
            "languages": None,
            "models_loaded": loaded,
            "device": self._device() if loaded else None,
        }

    async def initialize(self, params: dict) -> dict:
        if not await asyncio.to_thread(self._models.load_models):
            raise RpcError(MODEL_LOAD_FAILED, "The OCR models could not be loaded (see worker stderr)")
        device = self._device()
        # Not one of self._tasks: nobody waits for it, a shutdown least of all.
        if self._warm_up_task is None and device and device != "cpu":
            self._warm_up_task = asyncio.create_task(self._warm_up())
        return {"models_loaded": True, "device": device}

    async def _warm_up(self) -> None:
        started = time.perf_counter()
        try:
            await self._ocr.warm_up()
        except Exception as error:  # only costs the first page its head start
            log.warning("GPU warm-up failed: %s", error)
        else:
            log.info("GPU warmed up in %.1f s", time.perf_counter() - started)

    async def recognize_batch(self, params: dict) -> dict:
        images = params.get("images")
        if not isinstance(images, list) or not images or not all(isinstance(p, str) for p in images):
            raise RpcError(INVALID_PARAMS, "images must be a non-empty list of file paths")
        if not self._models.models_loaded():
            raise RpcError(NOT_INITIALIZED, "Models are not loaded; call initialize first")
        pages = await asyncio.gather(*(self._recognize(path) for path in images))
        return {"pages": list(pages)}

    async def _recognize(self, path: str) -> dict:
        try:
            text, layout = await self._ocr.run_ocr(path)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            # e.g. the file is missing or not an image. Surya's own failures
            # come back from run_ocr as "OCR Error: ..." text, as before.
            return {"image": path, "error": f"{type(error).__name__}: {error}"}
        return {"image": path, "text": text, "layout": layout}

    async def health(self, params: dict) -> dict:
        download = getattr(self._models, "download_progress", None)
        return {
            **({"model_download": {"done": download[0], "total": download[1]}} if download else {}),
            "status": "ok",
            "models_loaded": self._models.models_loaded(),
            # This health request is one of the tasks; do not count it.
            "requests_in_flight": max(len(self._tasks) - 1, 0),
        }

    async def shutdown(self, params: dict) -> dict:
        self.stopping.set()
        return {}


async def serve(stdin: BinaryIO, stdout: BinaryIO, **server_options) -> int:
    """Read requests until ``shutdown`` or end of input. Returns the exit code.

    ``server_options`` go to :class:`WorkerServer` (``models``, ``ocr``,
    ``device``, ``engine`` ...): ``workers/onnx`` and the backend's tests run
    this loop with their own OCR.
    """
    loop = asyncio.get_running_loop()
    lines: asyncio.Queue = asyncio.Queue()

    def read() -> None:
        # Blocking reads stay on a daemon thread: asyncio cannot wait on a
        # Windows console or pipe stdin portably.
        for line in iter(stdin.readline, b""):
            loop.call_soon_threadsafe(lines.put_nowait, line)
        loop.call_soon_threadsafe(lines.put_nowait, None)

    write_lock = threading.Lock()

    def write(data: bytes) -> None:
        with write_lock:
            stdout.write(data)
            stdout.flush()

    server = WorkerServer(write, **server_options)
    threading.Thread(target=read, name="stdin-reader", daemon=True).start()
    log.info("OCR worker ready (%s)", PROTOCOL)

    while not server.stopping.is_set():
        next_line = asyncio.ensure_future(lines.get())
        stop = asyncio.ensure_future(server.stopping.wait())
        done, _ = await asyncio.wait({next_line, stop}, return_when=asyncio.FIRST_COMPLETED)
        stop.cancel()
        if next_line not in done:
            next_line.cancel()
            break
        line = next_line.result()
        if line is None:
            log.info("stdin closed; stopping without waiting for work in flight")
            server.cancel_all()
            await asyncio.gather(*list(server._tasks), return_exceptions=True)
            return 0
        server.handle_line(line)

    # shutdown: answer everything already asked, then exit
    await server.drain()
    log.info("OCR worker stopped")
    return 0
