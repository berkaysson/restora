"""Archive a built worker so that the desktop app can download it.

    python pack.py rocm-gfx1200 dist/surya-worker
    python pack.py cpu dist/cpu/surya-worker

Writes ``dist/packages/<id>.zip`` and the package's entry in the backend's
``worker_packages.json``. The archives then have to be uploaded to the address
in that file. Needs Python 3.14 or later, like the backend that unpacks them
(Zstandard, which unpacks several times faster than LZMA).
"""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGE_LIST = HERE.parents[1] / "backend/infrastructure/ocr/worker_packages.json"
LEVEL = 15

#: PCI ids of the graphics cards each package is for; none: any machine.
VARIANTS = {
    "rocm-gfx1200": ["1002:7590"],  # Radeon RX 9060 (XT)
    "cpu": [],
}


def pack(variant: str, folder: Path, output: Path, level: int = LEVEL) -> dict:
    """Write the archive; returns its entry for the package list."""
    output.mkdir(parents=True, exist_ok=True)
    temporary = output / f"{variant}.tmp"
    installed_size = 0
    with zipfile.ZipFile(
        temporary, "w", zipfile.ZIP_ZSTANDARD, compresslevel=level
    ) as archive:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(folder))
                installed_size += path.stat().st_size
    with open(temporary, "rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    # The id changes with the content, so the app notices a new package.
    package_id = f"surya-{variant}-{digest[:8]}"
    archive_path = output / f"{package_id}.zip"
    temporary.replace(archive_path)
    return {
        "id": package_id,
        "gpus": VARIANTS[variant],
        "size": archive_path.stat().st_size,
        "installed_size": installed_size,
        "sha256": digest,
    }


def update_list(path: Path, variant: str, entry: dict) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    prefix = f"surya-{variant}-"
    others = [p for p in data["packages"] if not p["id"].startswith(prefix)]
    data["packages"] = sorted([*others, entry], key=lambda p: p["id"])
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("variant", choices=VARIANTS)
    parser.add_argument("folder", type=Path, help="folder with surya-worker.exe")
    args = parser.parse_args()
    if not (args.folder / "surya-worker.exe").exists():
        parser.error(f"no surya-worker.exe in {args.folder}")
    entry = pack(args.variant, args.folder, HERE / "dist" / "packages")
    update_list(PACKAGE_LIST, args.variant, entry)
    print(json.dumps(entry, indent=2))


if __name__ == "__main__":
    main()
