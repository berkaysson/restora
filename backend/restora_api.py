"""Entry point of ``restora-api.exe``: the backend as a child of the desktop shell.

Built with ``pyinstaller restora-api.spec``. For development without the shell,
``python main.py`` is still the way to run the backend.
"""

import argparse
import os
import sys


def main() -> None:
    parser = argparse.ArgumentParser(prog="restora-api")
    parser.add_argument("--data-dir", required=True, help="folder of restora.db and uploads/")
    parser.add_argument(
        "--local-dir", help="folder for the downloaded OCR worker and its models"
    )
    parser.add_argument("--port", type=int, default=0, help="0 (default) takes a free port")
    args = parser.parse_args()

    # A frozen Python ignores PYTHONIOENCODING, and pipes default to the Windows
    # code page, which cannot print the worker's progress bars.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

    # The database and uploads/ are relative to the working directory.
    os.makedirs(args.data_dir, exist_ok=True)
    os.chdir(args.data_dir)
    if args.local_dir:
        os.environ["RESTORA_LOCAL_DIR"] = args.local_dir
        # Read by Surya in the worker.
        os.environ.setdefault("MODEL_CACHE_DIR", os.path.join(args.local_dir, "models"))

    from main import app
    from server import run_sidecar

    if getattr(sys, "frozen", False):
        # PyInstaller points the DLL search path at its own folder and child
        # processes inherit that; the OCR worker must load its own DLLs.
        import ctypes

        ctypes.windll.kernel32.SetDllDirectoryW(None)

    run_sidecar(app, port=args.port)


if __name__ == "__main__":
    main()
