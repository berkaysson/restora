"""Restora OCR pipeline'ı için aşama bazlı benchmark.

Üretimdeki kod yolunu değiştirmeden çalıştırır: UploadDocumentUseCase ->
AsyncProcessingQueue -> ProcessPageUseCase -> WorkerOcrEngine (Surya worker süreci)
-> SQLite/dosya sistemi.
Aşama süreleri, gerçek fonksiyonların etrafına zamanlayıcı sarmalanarak ölçülür.
Veritabanı ve dosyalar geçici bir klasörde tutulur; gerçek `restora.db` ve
`uploads/` klasörüne dokunulmaz.

Ölçülen aşamalar (sayfa başına):
    rasterize        PDF sayfasını PNG'ye çevirme (PdfiumRasterizer.rasterize_page)
    ocr_total        OCR motorunun process_page'i (worker modunda IPC dahil)
      det_rec        Surya detection + recognition (yalnızca --in-process)
      layout         Surya layout analizi (yalnızca --in-process)
      grouping       _group_lines_into_blocks (yalnızca --in-process)
    db.*             Repository çağrıları (yöntem bazında)
    json_write       page_XXX_ocr.json yazımı
    page_total       ProcessPageUseCase.execute (sayfanın uçtan uca süresi)

Kullanım (repo kökünden):
    # OCR olmadan: rasterize + DB + dosya yükünü ölçer (Surya/torch gerekmez).
    # OCR yerine gerçek sayfa ortalamasında (~12 KB layout) sabit bir sonuç kullanılır.
    backend/venv/Scripts/python.exe benchmarks/run_benchmark.py benchmarks/samples/sample_20.pdf --no-ocr

    # Gerçek OCR, üretimdeki gibi worker sürecinde (Surya ve torch kurulu ortamda)
    python benchmarks/run_benchmark.py benchmarks/samples/sample_20.pdf --label gpu-baseline
    python benchmarks/run_benchmark.py kitap.pdf --pages 20 --concurrency 1

    # OCR bu süreçte: Surya'nın aşama dökümü (det_rec/layout/grouping) ve tepe VRAM
    python benchmarks/run_benchmark.py kitap.pdf --pages 4 --in-process

Sonuçlar benchmarks/results/ altına .json ve .md olarak yazılır.
"""

import argparse
import asyncio
import functools
import io
import json
import os
import platform
import statistics
import sys
import tempfile
import threading
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
RESULTS = Path(__file__).resolve().parent / "results"


class Stats:
    """Aşama adlarına göre süre (saniye) toplar."""

    def __init__(self) -> None:
        self.samples: Dict[str, List[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def add(self, stage: str, seconds: float) -> None:
        with self._lock:
            self.samples[stage].append(seconds)

    def wrap_sync(self, stage: str, fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            start = time.perf_counter()
            try:
                return fn(*args, **kwargs)
            finally:
                self.add(stage, time.perf_counter() - start)

        return wrapper

    def wrap_async(self, stage: str, fn):
        @functools.wraps(fn)
        async def wrapper(*args, **kwargs):
            start = time.perf_counter()
            try:
                return await fn(*args, **kwargs)
            finally:
                self.add(stage, time.perf_counter() - start)

        return wrapper

    def summary(self) -> Dict[str, dict]:
        result = {}
        for stage, values in sorted(self.samples.items()):
            ordered = sorted(values)
            result[stage] = {
                "count": len(values),
                "total_s": sum(values),
                "mean_ms": statistics.fmean(values) * 1000,
                "p50_ms": ordered[len(ordered) // 2] * 1000,
                "p95_ms": ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))] * 1000,
                "max_ms": ordered[-1] * 1000,
            }
        return result


class PeakRss:
    """Process RSS'ini arka planda örnekleyip tepe değeri tutar."""

    def __init__(self, interval: float = 0.1) -> None:
        import psutil

        self._process = psutil.Process()
        self._interval = interval
        self.peak = self._process.memory_info().rss
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            self.peak = max(self.peak, self._process.memory_info().rss)
            self._stop.wait(self._interval)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *_exc) -> None:
        self._stop.set()
        self._thread.join()


def _synthetic_layout():
    """--no-ocr için gerçekçi boyutta sahte OCR sonucu.

    Mevcut 522 gerçek sayfanın ortalaması: 30 satır, 8 layout bloğu, ~12 KB
    layout_json. Böylece DB okuma/yazma maliyeti gerçek kullanıma yakın ölçülür.
    """
    from domain.value_objects.ocr_result import LayoutData

    lines = []
    for i in range(30):
        y = 100 + i * 45
        lines.append(
            {
                "text": f"Örnek satır {i:02d} ile birlikte ortalama uzunlukta bir metin parçası",
                "confidence": 0.93,
                "bbox": [110.0, float(y), 1130.0, float(y + 32)],
                "polygon": [[110.0, float(y)], [1130.0, float(y)], [1130.0, float(y + 32)], [110.0, float(y + 32)]],
                "chars": [],
                "original_text_good": True,
                "words": [],
                "layout_labels": ["Text"],
                "position": i // 4 + 1,
            }
        )
    blocks = [
        {
            "label": "Text",
            "confidence": 0.97,
            "bbox": [100.0, 90.0 + b * 180, 1140.0, 260.0 + b * 180],
            "polygon": [[100.0, 90.0 + b * 180], [1140.0, 90.0 + b * 180], [1140.0, 260.0 + b * 180], [100.0, 260.0 + b * 180]],
            "position": b + 1,
        }
        for b in range(8)
    ]
    text = "\n".join(line["text"] for line in lines)
    return LayoutData(width=1785, height=2526, blocks=blocks, lines=lines), text


def _limit_pages(pdf_path: Path, pages: Optional[int]) -> bytes:
    data = pdf_path.read_bytes()
    if pdf_path.suffix.lower() != ".pdf" or not pages:
        return data
    import pypdfium2 as pdfium

    source = pdfium.PdfDocument(data)
    if pages >= len(source):
        return data
    target = pdfium.PdfDocument.new()
    target.import_pages(source, list(range(pages)))
    buffer = io.BytesIO()
    target.save(buffer)
    return buffer.getvalue()


def _environment(no_ocr: bool, worker_device: Optional[str] = None) -> dict:
    import psutil

    env = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cpu": platform.processor() or platform.machine(),
        "cpu_count": os.cpu_count(),
        "ram_gb": round(psutil.virtual_memory().total / 1e9, 1),
        "device": "none (--no-ocr)" if no_ocr else worker_device or "cpu",
    }
    if not no_ocr:
        try:
            import torch

            env["torch"] = torch.__version__
            if torch.cuda.is_available():
                props = torch.cuda.get_device_properties(0)
                env["device"] = f"cuda: {props.name} ({props.total_memory / 1e9:.1f} GB)"
        except ImportError:
            pass
        try:
            from importlib.metadata import version

            env["surya_ocr"] = version("surya-ocr")
        except Exception:
            pass
    return env


async def _run_pipeline(args, stats: Stats, workdir: Path) -> dict:
    import database

    database.DB_NAME = str(workdir / "bench.db")
    database.init_db()

    from application.use_cases.process_page import ProcessPageUseCase
    from application.use_cases.upload_document import UploadDocumentUseCase
    from domain.interfaces import IOCREngine
    from domain.value_objects.ocr_capabilities import OcrCapabilities
    from domain.value_objects.ocr_result import OCRResult
    from infrastructure.database.sqlite_document_repository import SqliteDocumentRepository
    from infrastructure.logging.websocket_logger import WebSocketLogger
    from infrastructure.pdf.pdfium_rasterizer import PdfiumRasterizer
    from infrastructure.queue.async_processing_queue import AsyncProcessingQueue
    from infrastructure.storage.local_file_storage import LocalFileStorage

    logger = WebSocketLogger()
    rasterizer = PdfiumRasterizer(logger)
    rasterizer.rasterize_page = stats.wrap_async("rasterize", rasterizer.rasterize_page)

    repository = SqliteDocumentRepository()
    for method in (
        "save",
        "get_by_id",
        "get_summary",
        "get_page",
        "save_page",
        "count_completed_pages",
        "count_finished_pages",
        "update_document_progress",
    ):
        if hasattr(repository, method):  # eski commit'lerle A/B için
            setattr(repository, method, stats.wrap_sync(f"db.{method}", getattr(repository, method)))

    storage = LocalFileStorage(base_dir=str(workdir / "uploads"))
    storage.save_json = stats.wrap_sync("json_write", storage.save_json)

    worker_engine = None

    if args.no_ocr:

        layout, text = _synthetic_layout()

        class NullOCREngine(IOCREngine):
            async def process_page(self, image_path, engine=None):
                return image_path, OCRResult(text, 0.9, 0.0), layout

            def status(self):
                from domain.value_objects.ocr_engine_status import OcrEngineStatus

                return OcrEngineStatus("ready", "cpu")

            async def capabilities(self):
                return OcrCapabilities("none", None, max_batch=1, device=None)

        ocr_engine = NullOCREngine()
    elif args.in_process:
        from infrastructure.ocr.worker_ocr_engine import page_from_worker
        from restora_surya import models, ocr  # main() yükledi

        models.rec_predictor = stats.wrap_sync("det_rec", models.rec_predictor)
        if models.layout_predictor:
            models.layout_predictor = stats.wrap_sync("layout", models.layout_predictor)
        ocr._group_lines_into_blocks = stats.wrap_sync("grouping", ocr._group_lines_into_blocks)

        class InProcessOCREngine(IOCREngine):
            async def process_page(self, image_path, engine=None):
                text, layout = await ocr.run_ocr(image_path)
                return (image_path, *page_from_worker(text, layout))

            async def capabilities(self):
                return OcrCapabilities("surya", None, max_batch=ocr.OCR_BATCH_SIZE, device=None)

        ocr_engine = InProcessOCREngine()
        if args.concurrency is None:
            args.concurrency = 2 * ocr.OCR_BATCH_SIZE
    else:
        from infrastructure.ocr.worker_ocr_engine import WorkerOcrEngine

        worker_engine = WorkerOcrEngine(logger=logger)
        start = time.perf_counter()
        if not await worker_engine.start():
            await worker_engine.stop()
            raise SystemExit("HATA: OCR worker modelleri yükleyemedi (stderr'e bakın).")
        args.model_load_s = time.perf_counter() - start
        args.device = worker_engine.device
        if args.concurrency is None:
            args.concurrency = (await worker_engine.capabilities()).pages_in_flight
        ocr_engine = worker_engine
    ocr_engine.process_page = stats.wrap_async("ocr_total", ocr_engine.process_page)
    if args.concurrency is None:  # --no-ocr
        args.concurrency = 2

    async def process(job_id: str, page_number: int, file_path: str) -> None:
        use_case = ProcessPageUseCase(
            repository, storage, ocr_engine, rasterizer=rasterizer, logger=logger
        )
        await use_case.execute(job_id, page_number, file_path)

    queue = AsyncProcessingQueue(
        page_processor=stats.wrap_async("page_total", process),
        max_concurrent=args.concurrency,
    )
    await queue.start()

    content = _limit_pages(args.input, args.pages)
    start = time.perf_counter()
    dto = await UploadDocumentUseCase(
        repository, storage, queue, rasterizer=rasterizer
    ).execute(args.input.name, content)
    await queue.queue.join()
    wall = time.perf_counter() - start
    await queue.stop()
    if worker_engine is not None:
        await worker_engine.stop()

    document = repository.get_by_id(dto.id)
    statuses: Dict[str, int] = defaultdict(int)
    ocr_errors = 0
    for page in document.pages:
        statuses[page.status.value] += 1
        text = page.ocr_result.text if page.ocr_result else ""
        if text.startswith("OCR Error") or text.startswith("OCR Modelleri"):
            ocr_errors += 1

    return {
        "pages": dto.total_pages,
        "wall_s": wall,
        "pages_per_min": dto.total_pages / wall * 60 if wall else 0.0,
        "page_statuses": dict(statuses),
        "ocr_errors": ocr_errors,
    }


def _failed_pages(result: dict) -> int:
    statuses = result["page_statuses"]
    return result["pages"] - statuses.get("completed", 0) + result["ocr_errors"]


def _markdown(report: dict) -> str:
    r, env = report["result"], report["environment"]
    failed = _failed_pages(r)
    lines = [
        f"# Benchmark: {report['label']}",
        "",
    ]
    if failed:
        lines += [
            f"> **UYARI: {failed} sayfa başarısız. Bu ölçüm geçersizdir;"
            " süreler hatalı sayfaları da içerir.**",
            "",
        ]
    lines += [
        f"- Tarih: {report['timestamp']}",
        f"- Girdi: `{report['input']}` ({r['pages']} sayfa)",
        f"- Mod: {report['mode']}, eşzamanlılık: {report['concurrency']}",
        f"- Ortam: Python {env['python']}, {env['platform']}, {env['cpu_count']} çekirdek, "
        f"{env['ram_gb']} GB RAM, cihaz: {env['device']}"
        + (f", torch {env['torch']}" if "torch" in env else "")
        + (f", surya-ocr {env['surya_ocr']}" if "surya_ocr" in env else ""),
        "",
        "| Metrik | Değer |",
        "|---|---|",
        f"| Toplam süre | {r['wall_s']:.2f} s |",
        f"| Hız | {r['pages_per_min']:.1f} sayfa/dk |",
        f"| Model yükleme | {report['model_load_s']:.2f} s |"
        if report["model_load_s"] is not None
        else "| Model yükleme | — |",
        f"| Tepe RSS | {report['peak_rss_mb']:.0f} MB |",
        f"| Tepe VRAM | {report['peak_vram_mb']:.0f} MB |"
        if report["peak_vram_mb"] is not None
        else "| Tepe VRAM | — |",
        f"| Sayfa durumları | {r['page_statuses']} |",
        f"| OCR hata metni dönen sayfa | {r['ocr_errors']} |",
        "",
        "| Aşama | Adet | Toplam (s) | Ort. (ms) | p50 (ms) | p95 (ms) | Maks (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for stage, s in report["stages"].items():
        lines.append(
            f"| {stage} | {s['count']} | {s['total_s']:.2f} | {s['mean_ms']:.1f} | "
            f"{s['p50_ms']:.1f} | {s['p95_ms']:.1f} | {s['max_ms']:.1f} |"
        )
    lines += [
        "",
        "Not: Eşzamanlılık > 1 iken aşama toplamları duvar saatini aşabilir.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Restora OCR pipeline benchmark'ı")
    parser.add_argument("input", type=Path, help="PDF veya görsel dosyası")
    parser.add_argument("--pages", type=int, help="PDF'in yalnızca ilk N sayfasını kullan")
    parser.add_argument("--concurrency", type=int, default=None, help="Kuyruk genişliği; varsayılan üretimdeki gibi motorun bildirdiği 2 × batch (batch varsayılanı 1)")
    parser.add_argument("--no-ocr", action="store_true", help="Surya'yı yükleme; OCR'ı boş sonuçla geç")
    parser.add_argument("--in-process", action="store_true", help="OCR'ı worker yerine bu süreçte çalıştır (aşama dökümü ve VRAM için)")
    parser.add_argument("--label", default=None, help="Sonuç dosyası etiketi")
    parser.add_argument("--keep", action="store_true", help="Geçici çalışma klasörünü silme")
    args = parser.parse_args()
    args.input = args.input.resolve()

    if args.no_ocr and args.in_process:
        parser.error("--no-ocr ve --in-process birlikte kullanılamaz")
    sys.path.insert(0, str(BACKEND))
    label = args.label or f"{args.input.stem}{'-no-ocr' if args.no_ocr else ''}"
    args.model_load_s = None  # worker modunda _run_pipeline doldurur
    args.device = None

    if args.in_process:
        sys.path.insert(0, str(ROOT / "workers" / "surya"))
        from restora_surya import models

        start = time.perf_counter()
        if not models.load_models():
            print("HATA: Surya modelleri yüklenemedi.", file=sys.stderr)
            return 1
        args.model_load_s = time.perf_counter() - start

    torch_cuda = None
    if args.in_process:
        try:
            import torch

            if torch.cuda.is_available():
                torch_cuda = torch.cuda
                torch_cuda.reset_peak_memory_stats()
        except ImportError:
            pass

    stats = Stats()
    workdir = Path(tempfile.mkdtemp(prefix="restora-bench-"))
    with PeakRss() as rss:
        result = asyncio.run(_run_pipeline(args, stats, workdir))

    report = {
        "label": label,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "input": args.input.name,
        "no_ocr": args.no_ocr,
        "mode": (
            "OCR yok (--no-ocr; sabit, gerçekçi boyutta sahte sonuç)" if args.no_ocr
            else "Surya OCR, bu süreçte (--in-process)" if args.in_process
            else "Surya OCR, worker sürecinde"
        ),
        "concurrency": args.concurrency,
        "environment": _environment(args.no_ocr, args.device),
        "model_load_s": args.model_load_s,
        "peak_rss_mb": rss.peak / 1e6,
        "peak_vram_mb": torch_cuda.max_memory_allocated() / 1e6 if torch_cuda else None,
        "result": result,
        "stages": stats.summary(),
    }

    RESULTS.mkdir(parents=True, exist_ok=True)
    stem = f"{datetime.now():%Y%m%d-%H%M%S}_{label}"
    (RESULTS / f"{stem}.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    markdown = _markdown(report)
    (RESULTS / f"{stem}.md").write_text(markdown, encoding="utf-8")
    print(markdown)
    print(f"Sonuçlar: {RESULTS / stem}.(json|md)")
    failed = _failed_pages(result)
    if failed:
        print(f"HATA: {failed} sayfa başarısız oldu; ölçüm geçersiz.", file=sys.stderr)

    if not args.keep:
        import shutil

        shutil.rmtree(workdir, ignore_errors=True)
    else:
        print(f"Çalışma klasörü: {workdir}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
