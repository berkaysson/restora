"""Download the Surya models with progress, before Surya looks for them.

Surya can do this itself, but it only draws progress bars and starts a 1.4 GB
file again when the connection drops. The folder layout is Surya's: it finds a
complete checkpoint (its manifest.json lists files that all exist) and does not
download anything.
"""

import json
import logging
import os
import time
from pathlib import Path
from typing import Callable, Iterable, List, Tuple

log = logging.getLogger(__name__)

CHUNK = 1024 * 1024
TIMEOUT = 30  # seconds without any data
ATTEMPTS = 5
RETRY_DELAY = 2  # seconds, times the attempt

Progress = Callable[[int, int], None]


def _is_complete(folder: Path) -> bool:
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        return all((folder / name).exists() for name in manifest["files"])
    except (OSError, ValueError, KeyError):
        return False


def _fetch(session, url: str, target: Path, size: int, on_bytes: Callable[[int], None]) -> None:
    """Download into ``target``.part, continuing where an earlier try stopped.

    ``on_bytes`` gets the bytes of this file that are there so far.
    """
    part = target.with_name(target.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    if have > size:
        have = 0
    headers = {"Range": f"bytes={have}-"} if have else {}
    if have < size or size == 0:
        with session.get(url, headers=headers, stream=True, timeout=TIMEOUT) as response:
            response.raise_for_status()
            if response.status_code != 206:  # the server sent the whole file
                have = 0
            with open(part, "ab" if have else "wb") as file:
                for chunk in response.iter_content(CHUNK):
                    file.write(chunk)
                    have += len(chunk)
                    on_bytes(have)
    if have != size:
        raise OSError(f"{url}: got {have} of {size} bytes")
    os.replace(part, target)


def _fetch_with_retries(session, url, target, size, on_bytes) -> None:
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return _fetch(session, url, target, size, on_bytes)
        except OSError as error:  # includes every requests exception
            if attempt == ATTEMPTS:
                raise
            log.warning("Download interrupted (%s); trying again", error)
            time.sleep(RETRY_DELAY * attempt)


def download_models(
    checkpoints: Iterable[str], cache_dir: str, base_url: str, on_progress: Progress
) -> None:
    """Fetch every checkpoint (``s3://name/version``) that is not complete yet."""
    import requests

    missing = []
    for checkpoint in dict.fromkeys(checkpoints):
        path = checkpoint.removeprefix("s3://")
        folder = Path(cache_dir) / path
        if not _is_complete(folder):
            missing.append((f"{base_url.rstrip('/')}/{path}", folder))
    if not missing:
        return

    with requests.Session() as session:
        manifests: List[Tuple[Path, bytes]] = []
        files: List[Tuple[str, Path, int]] = []
        for url, folder in missing:
            response = session.get(f"{url}/manifest.json", timeout=TIMEOUT)
            response.raise_for_status()
            manifests.append((folder, response.content))
            for name in response.json()["files"]:
                # Not compressed on the way, so that the length is the file's size.
                head = session.head(
                    f"{url}/{name}", timeout=TIMEOUT, headers={"Accept-Encoding": "identity"}
                )
                head.raise_for_status()
                files.append((f"{url}/{name}", folder / name, int(head.headers["Content-Length"])))
        session.headers["Accept-Encoding"] = "identity"

        total = sum(size for _, _, size in files)
        finished = 0
        log.info("Downloading the OCR models (%.1f GB)", total / 1e9)
        for url, target, size in files:
            target.parent.mkdir(parents=True, exist_ok=True)
            if not (target.exists() and target.stat().st_size == size):
                _fetch_with_retries(
                    session, url, target, size, lambda have: on_progress(finished + have, total)
                )
            finished += size
            on_progress(finished, total)

    # Last: only now is the checkpoint complete.
    for folder, manifest in manifests:
        (folder / "manifest.json").write_bytes(manifest)
    log.info("OCR models downloaded")
