"""Entry point: ``python -m restora_surya`` (run from ``workers/surya``)."""

import asyncio
import logging
import os
import sys

from .server import serve


def main() -> None:
    # stdout carries the protocol only. Anything else that prints (Surya,
    # transformers, tqdm, our own logs) goes to stderr.
    protocol_in = sys.stdin.buffer
    protocol_out = sys.stdout.buffer
    sys.stdout = sys.stderr
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    code = asyncio.run(serve(protocol_in, protocol_out))
    # After "shutdown" the stdin reader thread is still blocked in readline().
    # A normal interpreter exit then aborts ("could not acquire lock for
    # <stdin> at interpreter shutdown, possibly due to daemon threads"), so
    # flush and leave without finalizing.
    protocol_out.flush()
    sys.stderr.flush()
    os._exit(code)


if __name__ == "__main__":
    main()
