"""Ctrl+C must stop the server even after a client reset its connection."""

import socket
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]

# Closing the first connection fails the way it does when the client resets it
# at that moment. The server then gets a Ctrl+C (SIGINT).
CHILD = """
import asyncio, signal, socket, sys
from server import run

def reset_once(self, how):
    del socket.socket.shutdown
    print("RESET", flush=True)
    raise ConnectionResetError(10054, "reset by the client")

socket.socket.shutdown = reset_once

async def app(scope, receive, send):
    if scope["type"] == "lifespan":
        await receive()
        await send({"type": "lifespan.startup.complete"})
        await receive()
        print("CLEANUP", flush=True)
        await send({"type": "lifespan.shutdown.complete"})
        return
    await send({"type": "http.response.start", "status": 200,
                "headers": [(b"connection", b"close"), (b"content-length", b"2")]})
    await send({"type": "http.response.body", "body": b"ok"})
    asyncio.get_running_loop().call_later(0.5, signal.raise_signal, signal.SIGINT)

run(app, port=int(sys.argv[1]), graceful_shutdown=1)
"""


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _request(port: int, process: subprocess.Popen) -> bytes:
    while process.poll() is None:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1) as client:
                client.sendall(b"GET / HTTP/1.1\r\nHost: test\r\n\r\n")
                return client.recv(1024)
        except (ConnectionRefusedError, TimeoutError):
            continue
    return b""


def test_shutdown_finishes_and_cleans_up_after_a_client_reset():
    port = _free_port()
    # The child is watched through its output, which closes only
    # when the server itself is gone (a venv's python.exe is just a launcher).
    process = subprocess.Popen(
        [sys.executable, "-c", CHILD, str(port)],
        cwd=BACKEND,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        assert b"200 OK" in _request(port, process)
        output, _ = process.communicate(timeout=15)
    finally:
        if process.poll() is None:
            _kill_tree(process)

    if sys.platform == "win32":
        assert "RESET" in output
    assert "CLEANUP" in output


def _kill_tree(process: subprocess.Popen) -> None:
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        process.kill()
