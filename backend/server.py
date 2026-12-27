"""Runs the backend with uvicorn: ``python main.py``.

On Windows, a client that resets its connection while the server is closing it
makes asyncio skip its own bookkeeping (Python 3.12,
``_ProactorBasePipeTransport._call_connection_lost``). uvicorn then waits
forever for that connection when it shuts down: the shutdown event never runs,
the OCR worker keeps its GPU memory, and a second Ctrl+C does not help. A limit
on the graceful shutdown ends that wait; the shutdown event still runs after it.
"""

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
