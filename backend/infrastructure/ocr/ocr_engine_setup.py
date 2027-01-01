"""Which OCR engines there are on this computer, and where their files go.

- **Installed app** (``RESTORA_LOCAL_DIR``): both engines are downloaded when
  the user asks, into ``worker/<engine>`` and ``models/<engine>``.
- **Development**: they come from the repository. Surya runs as described in
  ``workers/surya/README.md``; the fast engine is there once its packaged
  worker or its virtual environment exists (``workers/onnx/README.md``).
"""

import os
from pathlib import Path
from typing import List, Optional

from domain.interfaces import ILogger
from infrastructure.ocr.ocr_engines import EngineSetup, OcrEngines, adopt_earlier_installation
from infrastructure.ocr.worker_ocr_engine import EXE_ENV, WorkerOcrEngine
from infrastructure.ocr.worker_package import (
    URL_ENV,
    WorkerInstaller,
    choose_package,
    installed_gpus,
    read_models_sizes,
    read_package_list,
)

#: Folder for downloaded programs and models; set by the desktop app only.
LOCAL_DIR_ENV = "RESTORA_LOCAL_DIR"

#: Packaged fast worker (onnx-worker.exe) to run in development.
FAST_EXE_ENV = "RESTORA_OCR_FAST_WORKER_EXE"

FAST_WORKER_DIR = Path(__file__).resolve().parents[3] / "workers" / "onnx"


def create_ocr_engines(logger: ILogger) -> OcrEngines:
    local_dir = os.environ.get(LOCAL_DIR_ENV)
    if local_dir and not os.environ.get(EXE_ENV):
        return _downloaded_engines(Path(local_dir), logger)
    return _development_engines(logger)


def _downloaded_engines(local: Path, logger: ILogger) -> OcrEngines:
    # In the worker folder, which the uninstaller removes along with the engines.
    settings = local / "worker" / "engines.json"
    adopt_earlier_installation(local / "worker", local / "models", settings)
    url, packages = read_package_list()
    url = os.environ.get(URL_ENV) or url
    models_sizes = read_models_sizes()
    gpus = installed_gpus()
    chosen = {
        engine: choose_package([p for p in packages if p.engine == engine], gpus)
        for engine in ("accurate", "fast")
    }
    # Surya takes minutes for a page on a processor.
    recommended = "accurate" if chosen["accurate"].gpus else "fast"
    setups: List[EngineSetup] = []
    for engine, package in chosen.items():
        worker_dir, models_dir = local / "worker" / engine, local / "models" / engine
        setups.append(
            EngineSetup(
                id=engine,
                worker=WorkerOcrEngine(
                    logger=logger,
                    installer=WorkerInstaller(
                        worker_dir, url, package, models_dir, models_sizes[engine]
                    ),
                    env={**os.environ, "MODEL_CACHE_DIR": str(models_dir)},
                ),
                package_size=package.size,
                models_size=models_sizes[engine],
                recommended=engine == recommended,
                folders=(worker_dir, models_dir),
            )
        )
    return OcrEngines(setups, settings, logger)


def _development_engines(logger: ILogger) -> OcrEngines:
    setups = [EngineSetup("accurate", WorkerOcrEngine(logger=logger), recommended=True)]
    fast = _development_fast_worker(logger)
    if fast is not None:
        setups.append(EngineSetup("fast", fast))
    return OcrEngines(setups, logger=logger)


def _development_fast_worker(logger: ILogger) -> Optional[WorkerOcrEngine]:
    exe = Path(os.environ.get(FAST_EXE_ENV) or FAST_WORKER_DIR / "dist/onnx-worker/onnx-worker.exe")
    python = FAST_WORKER_DIR / "venv/Scripts/python.exe"
    if python.exists() and not os.environ.get(FAST_EXE_ENV):
        command = [str(python), "-m", "restora_onnx"]
        return WorkerOcrEngine(logger=logger, command=command, cwd=FAST_WORKER_DIR)
    if exe.exists():
        return WorkerOcrEngine(logger=logger, command=[str(exe)], cwd=exe.parent)
    return None
