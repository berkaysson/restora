"""Install a packaged OCR worker when the user asks for its engine.

Surya's package contains a torch build for one kind of hardware and weighs up
to 2.5 GB, so workers are not part of the installer: the app downloads the one
for this machine. ``worker_packages.json`` lists them; ``workers/pack.py``
makes the archives and fills it in.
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
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from infrastructure.exceptions import OCREngineException

log = logging.getLogger(__name__)

PACKAGE_LIST = Path(__file__).with_name("worker_packages.json")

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
    engine: str = "accurate"
    exe: str = "surya-worker.exe"


def read_package_list(path: Path = PACKAGE_LIST) -> Tuple[str, List[WorkerPackage]]:
    """The address of the archives' folder, and the packages."""
    data = json.loads(path.read_text(encoding="utf-8"))
    packages = [WorkerPackage(**{**entry, "gpus": tuple(entry["gpus"])}) for entry in data["packages"]]
    return data["url"], packages


def read_models_sizes(path: Path = PACKAGE_LIST) -> Dict[str, int]:
    """Bytes of models each engine downloads besides its package."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return {"accurate": sum(model["size"] for model in data["models"]), **data["models_size"]}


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
        models_folder: Optional[Path] = None,
        models_size: int = 0,
    ):
        """
        Args:
            models_folder, models_size: What the worker downloads itself
                afterwards; the disk must have room for it too.
        """
        self._folder = Path(folder)
        self._url = f"{url.rstrip('/')}/{package.id}.zip"
        self._package = package
        self._models_folder = models_folder
        self._models_size = models_size
        self._cancelled = threading.Event()

    def cancel(self) -> None:
        """Make a running :meth:`install` stop soon; what it has stays for the next try."""
        self._cancelled.set()

    def install(self, on_progress: Progress) -> Path:
        """Path of the worker exe; downloads and unpacks the package if needed.

        Blocking. A broken download continues where it stopped, also after a
        restart of the app.

        Raises:
            PackageError: No connection, no space, or a damaged archive.
        """
        self._cancelled.clear()
        target = self._folder / self._package.id
        exe = target / self._package.exe
        if exe.exists():
            return exe
        archive = self._folder / f"{self._package.id}.zip.part"
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            self._check_space(archive)
            self._download(archive, on_progress)
            self._unpack(archive, target)
        except (OSError, http.client.HTTPException, zipfile.BadZipFile) as error:
            raise PackageError(f"OCR package could not be installed: {error}") from error
        self._remove_all_but(target)
        return exe

    def _check_space(self, archive: Path) -> None:
        have = archive.stat().st_size if archive.exists() else 0
        # The archive is deleted before the models are downloaded.
        needed = self._package.installed_size + max(
            self._package.size - have, self._models_missing()
        )
        free = shutil.disk_usage(self._folder).free
        if free < needed:
            raise PackageError(
                f"Not enough disk space for the OCR engine: {needed / 1e9:.1f} GB needed, "
                f"{free / 1e9:.1f} GB free",
                reason="space",
            )

    def _models_missing(self) -> int:
        """Bytes of models the worker still has to download."""
        if self._models_folder is None:
            return 0
        files = self._models_folder.rglob("*")
        return max(self._models_size - sum(f.stat().st_size for f in files if f.is_file()), 0)

    def models_problem(self) -> Optional[str]:
        """Why the worker probably has no models: "space", "network", or None: it has."""
        missing = self._models_missing()
        if not missing:
            return None
        return "space" if shutil.disk_usage(self._folder).free < missing else "network"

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
