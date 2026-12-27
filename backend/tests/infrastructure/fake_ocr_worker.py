"""The real worker protocol loop (restora_surya.server.serve) with a fake OCR.

Started by test_worker_ocr_engine.py as a child process. What a page does
depends on its file name:

    missing      run_ocr raises FileNotFoundError (a page error)
    crash-once   the first such page kills the process; later ones succeed
    crash        kills the process every time
    freeze-once  the first such page blocks the event loop (health stops
                 answering); later ones succeed
    slow         takes 1 s
    anything else succeeds at once: text = the path the worker got

"Once" is remembered in a marker file (FAKE_OCR_MARKER), so it survives the
restart. FAKE_OCR_INIT_FAIL=1 makes initialize fail; FAKE_OCR_DOWNLOAD=1
makes it report a model download for a moment first; FAKE_OCR_MAX_BATCH sets
the batch limit capabilities reports (default 1).
"""

import asyncio
import logging
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "workers" / "surya"))

from restora_surya.server import serve  # noqa: E402

log = logging.getLogger("restora_surya.ocr")
_loaded = False
models = SimpleNamespace(models_loaded=lambda: _loaded, download_progress=None)


def load_models() -> bool:
    global _loaded
    if os.environ.get("FAKE_OCR_DOWNLOAD") == "1":
        models.download_progress = (1_000, 4_000)
        time.sleep(0.5)
        models.download_progress = None
    _loaded = os.environ.get("FAKE_OCR_INIT_FAIL") != "1"
    return _loaded


def _first_time(tag: str) -> bool:
    marker = Path(os.environ["FAKE_OCR_MARKER"] + "." + tag)
    if marker.exists():
        return False
    marker.write_text("seen")
    return True


async def run_ocr(path: str):
    name = Path(path).name
    if "missing" in name:
        raise FileNotFoundError(path)
    if name.startswith("crash-once") and _first_time("crash"):
        os._exit(3)
    if name.startswith("crash") and not name.startswith("crash-once"):
        os._exit(3)
    if "freeze-once" in name and _first_time("freeze"):
        time.sleep(30)  # blocks the loop: no health answers
    if "slow" in name:
        await asyncio.sleep(1)
    log.info("Fake OCR: read %s", name)
    print("progress 50%\rprogress 100%", file=sys.stderr, flush=True)
    layout = {
        "width": 100,
        "height": 200,
        "layout_blocks": [],
        "text_lines": [{"text": "a", "confidence": 0.9}, {"text": "b", "confidence": 0.5}],
    }
    return path, layout


def main() -> None:
    protocol_in, protocol_out = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    models.load_models = load_models
    ocr = SimpleNamespace(OCR_BATCH_SIZE=int(os.environ.get("FAKE_OCR_MAX_BATCH", "1")), run_ocr=run_ocr)
    code = asyncio.run(
        serve(protocol_in, protocol_out, models=models, ocr=ocr, device=lambda: "fake")
    )
    protocol_out.flush()
    sys.stderr.flush()
    os._exit(code)  # same reason as restora_surya.__main__


if __name__ == "__main__":
    main()
