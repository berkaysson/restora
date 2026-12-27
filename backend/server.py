"""Runs the backend with uvicorn: ``python main.py``.

On Windows, a client that resets its connection while the server is closing it
makes asyncio skip its own bookkeeping (Python 3.12,
``_ProactorBasePipeTransport._call_connection_lost``). uvicorn then waits
forever for that connection when it shuts down: the shutdown event never runs,
the OCR worker keeps its GPU memory, and a second Ctrl+C does not help. A limit
on the graceful shutdown ends that wait; the shutdown event still runs after it.
"""

import os
import threading

import uvicorn

#: Seconds that open requests get to finish on shutdown.
GRACEFUL_SHUTDOWN_SECONDS = 5


def run(
    app,
    host: str = "127.0.0.1",
    port: int = 8000,
    graceful_shutdown: int = GRACEFUL_SHUTDOWN_SECONDS,
) -> None:
    """Serve ``app`` until Ctrl+C."""
    uvicorn.run(app, host=host, port=port, timeout_graceful_shutdown=graceful_shutdown)


#: Start of the stdout line that tells the desktop shell the server is ready.
READY_PREFIX = "RESTORA_API_READY port="


class _SidecarServer(uvicorn.Server):
    async def startup(self, sockets=None) -> None:
        await super().startup(sockets=sockets)
        if self.started:
            port = self.servers[0].sockets[0].getsockname()[1]
            print(f"{READY_PREFIX}{port}", flush=True)


def run_sidecar(app, port: int = 0, graceful_shutdown: int = GRACEFUL_SHUTDOWN_SECONDS) -> None:
    """Serve ``app`` for a parent process (the desktop shell) until it closes our stdin.

    Port 0 takes a free port. Once startup is done, one stdout line reports it
    (``READY_PREFIX``). The pipe also closes when the parent crashes, so the
    server and its OCR worker never outlive it.
    """
    server = _SidecarServer(
        uvicorn.Config(
            app, host="127.0.0.1", port=port, timeout_graceful_shutdown=graceful_shutdown
        )
    )

    def stop_when_stdin_closes() -> None:
        # os.read, not sys.stdin: a thread blocked in sys.stdin holds its lock and
        # aborts the interpreter's exit.
        while os.read(0, 4096):
            pass
        server.should_exit = True

    threading.Thread(target=stop_when_stdin_closes, name="stdin-watch", daemon=True).start()
    server.run()
