"""Entry point: ``python -m restora_onnx`` (run from ``workers/onnx``)."""

import asyncio
import logging
import os
import sys

from restora_surya.server import serve

from . import models, ocr


def main() -> None:
    # stdout carries the protocol only; prints and logs go to stderr.
    protocol_in = sys.stdin.buffer
    protocol_out = sys.stdout.buffer
    sys.stdout = sys.stderr
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    async def run() -> None:
        code = await serve(
            protocol_in,
            protocol_out,
            models=models,
            ocr=ocr,
            device=models.device,
            engine=models.ENGINE,
            engine_version=lambda: models.ENGINE_VERSION,
        )
        # Leave without finalizing, like the Surya worker: the stdin reader
        # still blocks in readline(), which aborts a normal exit.
        protocol_out.flush()
        sys.stderr.flush()
        os._exit(code)

    asyncio.run(run())


if __name__ == "__main__":
    main()
