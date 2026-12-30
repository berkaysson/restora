"""Entry point of ``onnx-worker.exe`` (see ``onnx-worker.spec``)."""

import sys

from restora_onnx.__main__ import main

if __name__ == "__main__":
    # A frozen Python ignores PYTHONIOENCODING; the backend reads our log as UTF-8.
    sys.stderr.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    main()
