"""Download and load the models, once, when ``initialize`` asks for them."""

import hashlib
import logging
import os
from pathlib import Path
from typing import Dict, NamedTuple, Optional, Tuple

from restora_surya.download import fetch_with_retries

log = logging.getLogger(__name__)

ENGINE = "ppocr"
ENGINE_VERSION = "v6-latin"

#: Folder for downloaded models; the desktop app sets it (see backend/restora_api.py).
CACHE_ENV = "MODEL_CACHE_DIR"
#: "cpu" keeps the models off the graphics card.
DEVICE_ENV = "RESTORA_ONNX_DEVICE"

BASE_URL = "https://huggingface.co/PaddlePaddle"


class ModelFile(NamedTuple):
    model: str
    revision: str
    name: str
    size: int
    sha256: str


DETECTION = "PP-OCRv6_small_det_onnx"
RECOGNITION = "latin_PP-OCRv5_mobile_rec_onnx"
LAYOUT = "PP-DocLayoutV3_onnx"

#: Fixed revisions of PaddlePaddle's own files (Apache 2.0), checked after download.
FILES = (
    ModelFile(DETECTION, "28fe5895c24fd108c19eb3e8479f4ab385fbfc62", "inference.onnx", 9880512,
              "d73e0058b7a8086bbd57f3d10b8bcd4ff95363f67e06e2762b5e814fe9c9410e"),
    ModelFile(DETECTION, "28fe5895c24fd108c19eb3e8479f4ab385fbfc62", "inference.yml", 885,
              "193f435274bf9f0b5f71a929bbfbcf148282df7e633b34e7c373e8f44741b516"),
    ModelFile(RECOGNITION, "89d3a50e2c27e2e7cceeab0e944c25c807d5db4f", "inference.onnx", 8042023,
              "7888113072263cb471b93f66dd5e2ad70548dc526fa1ace760d0d973dd121498"),
    ModelFile(RECOGNITION, "89d3a50e2c27e2e7cceeab0e944c25c807d5db4f", "inference.yml", 6817,
              "0bbe984570f597af3638e50bdf2e8276f3ab26a61966096538b3b0d1849f5c84"),
    ModelFile(LAYOUT, "46bbdf188bb0a772c08aed74882ce7e51a8f1ea6", "inference.onnx", 130502049,
              "45bf71750b00739a41fc209f132eb104a4d6b5bb29483c9078164d8b87cf28ba"),
    ModelFile(LAYOUT, "46bbdf188bb0a772c08aed74882ce7e51a8f1ea6", "inference.yml", 1482,
              "506fcfac13b3b546ae40d7886b44126420f392adb694e3f8bb6a6286a1f90fdc"),
)

#: (bytes done, bytes in total) while the models are being downloaded
download_progress: Optional[Tuple[int, int]] = None

#: The loaded :class:`restora_onnx.engine.Engine`
engine = None


def models_folder(environ: Dict[str, str] = os.environ) -> Path:
    base = environ.get(CACHE_ENV)
    return (Path(base) if base else Path.home() / ".cache" / "restora") / "ppocr"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        while chunk := file.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def download(folder: Path, base_url: str = BASE_URL, files=FILES) -> None:
    """Fetch the files that are missing. A file with its final name was checked."""
    global download_progress
    missing = [f for f in files if not (folder / f.model / f.name).exists()]
    if not missing:
        return
    import requests

    total, finished = sum(f.size for f in missing), 0
    log.info("Downloading the OCR models (%.0f MB)", total / 1e6)
    try:
        with requests.Session() as session:
            session.headers["Accept-Encoding"] = "identity"
            for file in missing:
                target = folder / file.model / file.name
                target.parent.mkdir(parents=True, exist_ok=True)
                unchecked = target.with_name(target.name + ".new")

                def on_bytes(have: int, before: int = finished) -> None:
                    global download_progress
                    download_progress = (before + have, total)

                url = f"{base_url}/{file.model}/resolve/{file.revision}/{file.name}"
                fetch_with_retries(session, url, unchecked, file.size, on_bytes)
                if _sha256(unchecked) != file.sha256:
                    unchecked.unlink()
                    raise OSError(f"{file.model}/{file.name} is damaged")
                os.replace(unchecked, target)
                finished += file.size
                download_progress = (finished, total)
    finally:
        download_progress = None
    log.info("OCR models downloaded")


def models_loaded() -> bool:
    return engine is not None


def device() -> Optional[str]:
    return engine.device if engine else None


def load_models() -> bool:
    """Download the models if needed and load them. False if that failed (logged)."""
    global engine
    if engine is not None:
        return True
    folder = models_folder()
    try:
        download(folder)
    except Exception as error:
        log.error("OCR models could not be downloaded: %s", error)
        return False
    try:
        from .engine import Engine

        engine = Engine(folder, use_gpu=os.environ.get(DEVICE_ENV, "").lower() != "cpu")
    except Exception as error:
        log.error("OCR models could not be loaded: %s", error)
        return False
    log.info("OCR models loaded (%s)", engine.device)
    return True
