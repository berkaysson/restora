from fastapi import APIRouter
from api.routers.ocr import router as ocr_router
from api.routers.documents import router as documents_router
from api.routers.websocket import router as websocket_router
from api.routers.logs import router as logs_router
from api.routers.logs_api import router as logs_api_router
from api.routers.engine_status import router as engine_status_router
from api.routers.engines import router as engines_router

api_router = APIRouter()
api_router.include_router(ocr_router)
api_router.include_router(documents_router)
api_router.include_router(websocket_router)
api_router.include_router(logs_router)
api_router.include_router(logs_api_router)
api_router.include_router(engine_status_router)
api_router.include_router(engines_router)

