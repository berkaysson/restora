from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import asyncio, os, time
from database import init_db
from logger import log_manager
from api.router import api_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await start_application()
    yield
    await stop_application()


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# Resimleri frontend'e sunmak için statik yol. Veritabanı ve LocalFileStorage gibi
# çalışma klasörüne göre; paketlenmiş exe'de kod ile veri ayrı klasörlerdedir.
UPLOAD_DIR = os.path.abspath("uploads")

if not os.path.exists(UPLOAD_DIR):
    os.makedirs(UPLOAD_DIR)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")


@app.middleware("http")
async def log_requests(request: Request, call_next):
    client_host = request.client.host if request.client else "unknown"
    await log_manager.log(
        f"Request: {request.method} {request.url.path} from {client_host}", "backend"
    )
    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time
    await log_manager.log(
        f"Response: {response.status_code} (took {duration:.2f}s)", "backend"
    )
    return response


#: Starts OCR and then the queue; see start_processing.
_processing_start: asyncio.Task | None = None


async def start_processing(ocr_engine, task_queue) -> None:
    """Load the OCR models, then let the queue work on the pages.

    Runs in the background: the API serves requests meanwhile, and pages
    uploaded before the models are ready wait in the queue. On the first start of
    the desktop app that includes the user agreeing to download OCR.
    """
    # OCR ayrı süreçte (workers/surya) çalışır; worker burada başlatılıp modelleri
    # yükler (Aşama 2.3). Başarısızsa motor kendisi loglar; sayfalar hata alır ve
    # sonraki sayfa worker'ı yeniden başlatmayı dener.
    # Kuyruk genişliği motorun bildirdiği batch limitinden gelir (Aşama 2.4).
    width = None
    try:
        if await ocr_engine.start():
            capabilities = await ocr_engine.capabilities()
            width = capabilities.pages_in_flight
            await log_manager.log(
                f"System: OCR engine {capabilities.engine} {capabilities.engine_version or ''} "
                f"on {capabilities.device or 'unknown device'}, batch {capabilities.max_batch}; "
                f"queue keeps {width} pages in flight.",
                "system",
            )
    except Exception as e:
        await log_manager.log(f"System Error: OCR engine failed to start: {e}", "system")
    await task_queue.start(width)


async def start_application() -> None:
    """Initialize application on startup."""
    await log_manager.log("FastAPI: Application starting...", "backend")

    from api.dependencies import (
        get_ocr_engine,
        get_recover_unfinished_pages_use_case,
        get_task_queue,
    )

    # Also ensure uploads exists here just in case logging needs it or logic
    if not os.path.exists(UPLOAD_DIR):
        os.makedirs(UPLOAD_DIR)
        await log_manager.log(f"System: Created '{UPLOAD_DIR}' directory.", "system")

    db_ready = False
    try:
        init_db()
        db_ready = True
        await log_manager.log("System: Database initialized successfully.", "system")
    except Exception as e:
        await log_manager.log(
            f"System Error: Database initialization failed: {e}", "system"
        )

    global _processing_start
    _processing_start = asyncio.create_task(start_processing(get_ocr_engine(), get_task_queue()))

    # Önceki oturumda yarım kalan sayfaları yeniden kuyruğa al (E8)
    if db_ready:
        try:
            await get_recover_unfinished_pages_use_case().execute()
        except Exception as e:
            await log_manager.log(
                f"System Error: Recovering unfinished pages failed: {e}", "system"
            )


# Register API Routers
app.include_router(api_router, prefix="/api/v2")


async def stop_application() -> None:
    """Clean up on shutdown."""
    await log_manager.log("FastAPI: Application shutting down...", "backend")

    from api.dependencies import get_ocr_engine, get_task_queue

    # Modeller hâlâ yükleniyorsa kuyruk kapanıştan sonra başlamasın
    if _processing_start is not None:
        _processing_start.cancel()
        await asyncio.gather(_processing_start, return_exceptions=True)
    new_queue = get_task_queue()
    await new_queue.stop()
    await get_ocr_engine().stop()


if __name__ == "__main__":
    from server import run

    run(app)
