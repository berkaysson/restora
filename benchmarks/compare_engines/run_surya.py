"""Read page images with the current Surya worker code; same output as run_ppocr.py.

    python run_surya.py OUT.json PAGE.png ...      (in the worker's environment)
"""

import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "workers/surya"))

from restora_surya import models, ocr  # noqa: E402
from usage import process_usage  # noqa: E402


async def main() -> None:
    out, pages = Path(sys.argv[1]), [Path(p) for p in sys.argv[2:]]
    start = time.perf_counter()
    assert models.load_models()
    await ocr.warm_up()
    result = {"engine": "surya-0.17.1", "startup": time.perf_counter() - start, "pages": {}}
    for page in pages:
        begin = time.perf_counter()
        _, layout = await ocr.run_ocr(str(page))
        layout["seconds"] = {"total": time.perf_counter() - begin}
        result["pages"][page.stem] = layout
    result["usage"] = process_usage()
    out.write_text(json.dumps(result, ensure_ascii=False), "utf-8")
    print(result["engine"], f"startup {result['startup']:.1f}s", [round(p["seconds"]["total"], 2) for p in result["pages"].values()], result["usage"])


asyncio.run(main())
