from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import os, time
from database import init_db
from logger import log_manager
from api.router import api_router

app = FastAPI()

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


# Startup and Shutdown Events
@app.on_event("startup")
async def startup_event():
    """Initialize application on startup."""
    await log_manager.log("FastAPI: Application starting...", "backend")

    from api.dependencies import (
        get_ocr_engine,
        get_recover_unfinished_pages_use_case,
        get_task_queue,
        set_task_queue_width,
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

    # OCR ayrı süreçte (workers/surya) çalışır; worker burada başlatılıp modelleri
    # yükler (Aşama 2.3). Kuyruk ve kurtarılan sayfalar başlamadan önce hazır olmalı.
    # Başarısızsa motor kendisi loglar; sayfalar hata alır ve sonraki sayfa
    # worker'ı yeniden başlatmayı dener.
    # Kuyruk genişliği motorun bildirdiği batch limitinden gelir (Aşama 2.4).
    ocr_engine = get_ocr_engine()
    if await ocr_engine.start():
        capabilities = await ocr_engine.capabilities()
        set_task_queue_width(capabilities.pages_in_flight)
        await log_manager.log(
            f"System: OCR engine {capabilities.engine} {capabilities.engine_version or ''} "
            f"on {capabilities.device or 'unknown device'}, batch {capabilities.max_batch}; "
            f"queue keeps {capabilities.pages_in_flight} pages in flight.",
            "system",
        )

    new_queue = get_task_queue()
    await new_queue.start()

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


@app.on_event("shutdown")
async def shutdown_event():
    """Clean up on shutdown."""
    await log_manager.log("FastAPI: Application shutting down...", "backend")

    from api.dependencies import get_ocr_engine, get_task_queue

    new_queue = get_task_queue()
    await new_queue.stop()
    await get_ocr_engine().stop()


if __name__ == "__main__":
    from server import run

    run(app)
