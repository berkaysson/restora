"""Restora's fast OCR worker: PaddleOCR models on ONNX Runtime.

Runs as its own process (``python -m restora_onnx``) and speaks the same
protocol as the Surya worker (``contracts/ocr-worker.v1.json``). The protocol
loop, the batcher and the download code are the Surya worker's; importing them
loads neither torch nor Surya. Importing this package loads no models either.
"""

import sys
from pathlib import Path

if not getattr(sys, "frozen", False):  # the packaged worker has them built in
    sys.path.append(str(Path(__file__).resolve().parents[2] / "surya"))
