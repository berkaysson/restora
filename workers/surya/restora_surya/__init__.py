"""Restora's Surya OCR worker.

Runs as its own process (``python -m restora_surya``) and talks JSON-RPC 2.0
over stdin/stdout, one message per line, as described by
``contracts/ocr-worker.v1.json``. Importing the package is cheap: torch and
Surya are loaded only by the ``initialize`` command.
"""

PROTOCOL = "ocr-worker.v1"
