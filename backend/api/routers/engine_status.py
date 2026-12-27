"""
OCR Engine Status WebSocket Router (v2).

Tells the frontend whether OCR runs on the CPU or a GPU.
"""

import asyncio

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from api.dependencies import get_ocr_engine_status_use_case
from application.use_cases.get_ocr_engine_status import GetOcrEngineStatusUseCase

router = APIRouter(prefix="/ws", tags=["Real-time Updates"])

#: Seconds between looks at the engine; only changes are sent.
CHECK_INTERVAL = 1.0


async def _send_changes(websocket: WebSocket, use_case: GetOcrEngineStatusUseCase) -> None:
    sent = None
    while True:
        status = use_case.execute()
        if status != sent:
            await websocket.send_json(status.model_dump())
            sent = status
        await asyncio.sleep(CHECK_INTERVAL)


@router.websocket("/engine")
async def engine_status_websocket(
    websocket: WebSocket,
    use_case: GetOcrEngineStatusUseCase = Depends(get_ocr_engine_status_use_case),
) -> None:
    """Sends the current engine status, then every change of it."""
    await websocket.accept()
    sender = asyncio.create_task(_send_changes(websocket, use_case))
    try:
        while True:
            await websocket.receive_text()  # only to notice the disconnect
    except WebSocketDisconnect:
        pass
    finally:
        sender.cancel()
        await asyncio.gather(sender, return_exceptions=True)
