from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import asyncio, os, time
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


# Resimleri frontend'e sunmak için statik yol
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")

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

    from api.dependencies import get_recover_unfinished_pages_use_case, get_task_queue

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

    # Surya modelleri artık import sırasında değil, burada yüklenir (Aşama 2.1).
    # Kuyruk ve kurtarılan sayfalar başlamadan önce hazır olmalı.
    from infrastructure.ocr.surya_ocr_engine import SuryaOCREngine

    await log_manager.log("System: Loading OCR models...", "system")
    if await asyncio.to_thread(SuryaOCREngine.load_models):
        await log_manager.log("System: OCR models loaded.", "system")
    else:
        await log_manager.log(
            "System Error: OCR models could not be loaded; pages get an error text until restart.",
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

    from api.dependencies import get_task_queue

    new_queue = get_task_queue()
    await new_queue.stop()
