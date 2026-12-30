"""Install the packaged OCR worker (surya-worker.exe) once the user agrees.

The package contains a torch build for one kind of hardware and weighs up to
2.5 GB, so it is not part of the installer: the app downloads the one for this
machine. ``worker_packages.json`` lists them; ``workers/surya/pack.py`` makes
the archives and fills it in. It also lists the models, which the worker
downloads itself, so that the app can say beforehand how much is missing.
"""

import ctypes
import hashlib
import http.client
import json
import logging
import os
import re
import shutil
import sys
import threading
import time
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

from domain.value_objects.ocr_engine_status import OcrSetup
from infrastructure.exceptions import OCREngineException

log = logging.getLogger(__name__)

PACKAGE_LIST = Path(__file__).with_name("worker_packages.json")
EXE_NAME = "surya-worker.exe"

#: Where the archives are, instead of the published address (tests, mirrors).
URL_ENV = "RESTORA_OCR_PACKAGE_URL"

CHUNK = 1024 * 1024
TIMEOUT = 30  # seconds without any data
ATTEMPTS = 5
RETRY_DELAY = 2  # seconds, times the attempt

Progress = Callable[[int, int], None]


class PackageError(OCREngineException):
    """The OCR package could not be installed."""

    def __init__(self, message: str, reason: str = "other"):
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class WorkerPackage:
    #: Also the name of the archive and of the installed folder; new content, new id.
    id: str
    #: PCI ids ("1002:7590") of the graphics cards it is for; none: any machine.
    gpus: Tuple[str, ...]
    size: int
    installed_size: int
    sha256: str


@dataclass(frozen=True)
class ModelFolder:
    """One of Surya's checkpoints, as workers/surya/restora_surya/download.py stores it."""

    path: str
    size: int

    def is_complete(self, cache: Path) -> bool:
        folder = cache / self.path
        try:
            manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
            return all((folder / name).exists() for name in manifest["files"])
        except (OSError, ValueError, KeyError):
            return False

    def downloaded(self, cache: Path) -> int:
        files = (cache / self.path).glob("*")
        return min(sum(file.stat().st_size for file in files if file.is_file()), self.size)


def read_package_list(
    path: Path = PACKAGE_LIST,
) -> Tuple[str, List[WorkerPackage], List[ModelFolder]]:
    """The address of the archives' folder, the packages, and the models."""
    data = json.loads(path.read_text(encoding="utf-8"))
    packages = [WorkerPackage(**{**entry, "gpus": tuple(entry["gpus"])}) for entry in data["packages"]]
    return data["url"], packages, [ModelFolder(**entry) for entry in data["models"]]


def installed_gpus() -> List[str]:
    """PCI ids of the active graphics cards, e.g. ``["1002:7590"]``."""
    if sys.platform != "win32":
        return []

    class DisplayDevice(ctypes.Structure):
        _fields_ = [
            ("cb", ctypes.c_uint32),
            ("name", ctypes.c_wchar * 32),
            ("description", ctypes.c_wchar * 128),
            ("flags", ctypes.c_uint32),
            ("id", ctypes.c_wchar * 128),
            ("key", ctypes.c_wchar * 128),
        ]

    found = []
    device = DisplayDevice(cb=ctypes.sizeof(DisplayDevice))
    index = 0
    while ctypes.windll.user32.EnumDisplayDevicesW(None, index, ctypes.byref(device), 0):
        if match := re.search(r"VEN_([0-9A-F]{4})&DEV_([0-9A-F]{4})", device.id.upper()):
            found.append(f"{match[1]}:{match[2]}".lower())
        index += 1
    return list(dict.fromkeys(found))


def choose_package(packages: Sequence[WorkerPackage], gpus: Sequence[str]) -> WorkerPackage:
    """The package made for one of these cards, else the one that runs anywhere."""
    for package in packages:
        if set(package.gpus) & set(gpus):
            return package
    for package in packages:
        if not package.gpus:
            return package
    raise PackageError("There is no OCR package for this computer")


class WorkerInstaller:
    """Keeps one unpacked worker package in ``folder``."""

    def __init__(
        self,
        folder: Path,
        url: str,
        package: WorkerPackage,
        models: Sequence[ModelFolder] = (),
        models_folder: Path = Path(),
    ):
        self._folder = Path(folder)
        self._url = f"{url.rstrip('/')}/{package.id}.zip"
        self._package = package
        self._models = models
        self._models_folder = Path(models_folder)
        self._cancelled = threading.Event()

    def cancel(self) -> None:
        """Make a running :meth:`install` stop soon; what it has stays for the next try."""
        self._cancelled.set()

    def missing(self) -> Optional[OcrSetup]:
        """What still has to be downloaded, models included; None: nothing."""
        models = [m for m in self._models if not m.is_complete(self._models_folder)]
        models_size = sum(m.size for m in models)
        models_done = sum(m.downloaded(self._models_folder) for m in models)
        # An installed worker counts as done, so that a setup that goes on after a
        # restart shows the same progress.
        package_size = package_done = self._package.size if models else 0
        unpacked = 0
        if not (self._folder / self._package.id / EXE_NAME).exists():
            package_size = self._package.size
            unpacked = self._package.installed_size
            archive = self._archive()
            have = archive.stat().st_size if archive.exists() else 0
            package_done = min(have, package_size)
        if not package_size and not models:
            return None
        return OcrSetup(
            total_bytes=package_size + models_size,
            done_bytes=package_done + models_done,
            # The archive is deleted before the models are downloaded.
            disk_bytes=unpacked + max(package_size - package_done, models_size - models_done),
            gpu=bool(self._package.gpus),
        )

    def _archive(self) -> Path:
        return self._folder / f"{self._package.id}.zip.part"

    def install(self, on_progress: Progress) -> Path:
        """Path of the worker exe; downloads and unpacks the package if needed.

        Blocking. A broken download continues where it stopped, also after a
        restart of the app.

        Raises:
            PackageError: No connection, no space, or a damaged archive.
        """
        self._cancelled.clear()
        target = self._folder / self._package.id
        archive = self._archive()
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            self._check_space()
            if (target / EXE_NAME).exists():
                return target / EXE_NAME
            self._download(archive, on_progress)
            self._unpack(archive, target)
        except (OSError, http.client.HTTPException, zipfile.BadZipFile) as error:
            raise PackageError(f"OCR package could not be installed: {error}") from error
        self._remove_all_but(target)
        return target / EXE_NAME

    def _check_space(self) -> None:
        missing = self.missing()
        needed = missing.disk_bytes if missing else 0
        free = shutil.disk_usage(self._folder).free
        if free < needed:
            raise PackageError(
                f"Not enough disk space for OCR: {needed / 1e9:.1f} GB needed, "
                f"{free / 1e9:.1f} GB free",
                reason="space",
            )

    def _stop_if_cancelled(self) -> None:
        if self._cancelled.is_set():
            raise PackageError("OCR package installation was cancelled")

    def _download(self, archive: Path, on_progress: Progress) -> None:
        for attempt in range(1, ATTEMPTS + 1):
            try:
                self._download_rest(archive, on_progress)
                break
            except (OSError, http.client.HTTPException) as error:
                if attempt == ATTEMPTS:
                    raise PackageError(
                        f"OCR package could not be downloaded: {error}", reason="network"
                    ) from error
                log.warning("Download interrupted (%s); trying again", error)
                self._cancelled.wait(RETRY_DELAY * attempt)
                self._stop_if_cancelled()
        digest = hashlib.sha256()
        with open(archive, "rb") as file:
            while chunk := file.read(CHUNK):
                digest.update(chunk)
        if digest.hexdigest() != self._package.sha256:
            archive.unlink()  # continuing would keep the damage
            raise PackageError("The downloaded OCR package is damaged", reason="damaged")

    def _download_rest(self, archive: Path, on_progress: Progress) -> None:
        size = self._package.size
        have = archive.stat().st_size if archive.exists() else 0
        if have > size:
            have = 0
        if have:
            on_progress(have, size)
        if have < size:
            request = urllib.request.Request(self._url)
            if have:
                request.add_header("Range", f"bytes={have}-")
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                if response.status != 206:  # the server sent the whole file
                    have = 0
                with open(archive, "ab" if have else "wb") as file:
                    while chunk := response.read(CHUNK):
                        self._stop_if_cancelled()
                        file.write(chunk)
                        have += len(chunk)
                        on_progress(have, size)
        if have != size:
            raise OSError(f"got {have} of {size} bytes")

    def _unpack(self, archive: Path, target: Path) -> None:
        # Renamed at the end: a folder with the final name is always complete.
        unpacking = target.with_name(target.name + ".unpacking")
        shutil.rmtree(unpacking, ignore_errors=True)
        with zipfile.ZipFile(archive) as content:
            for member in content.infolist():
                self._stop_if_cancelled()
                content.extract(member, unpacking)
        for attempt in range(10):
            try:
                os.replace(unpacking, target)
                break
            except PermissionError:  # a virus scanner still reads the new files
                if attempt == 9:
                    raise
                time.sleep(1)
        archive.unlink()

    def _remove_all_but(self, target: Path) -> None:
        """Remove packages of earlier versions, and their leftovers."""
        for path in self._folder.iterdir():
            if path != target:
                shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)
