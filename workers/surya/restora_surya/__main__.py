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

    async def run() -> None:
        code = await serve(protocol_in, protocol_out)
        # Leave without finalizing. asyncio.run would wait for the GPU thread
        # (a warm-up, or a page nobody waits for any more), and after "shutdown"
        # the stdin reader still blocks in readline(), which aborts a normal
        # interpreter exit ("could not acquire lock for <stdin>").
        protocol_out.flush()
        sys.stderr.flush()
        os._exit(code)

    asyncio.run(run())


if __name__ == "__main__":
    main()
