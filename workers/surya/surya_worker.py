"""Entry point of ``surya-worker.exe`` (see ``surya-worker.spec``)."""

import sys

from restora_surya.__main__ import main

if __name__ == "__main__":
    # A frozen Python ignores PYTHONIOENCODING; the backend reads our log as UTF-8.
    sys.stderr.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    main()
