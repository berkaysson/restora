"""Install and remove OCR engines. Their progress comes over ``/ws/engine``."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api.dependencies import get_manage_ocr_engines_use_case
from application.dto.engine_dto import OcrEnginesDTO
from application.use_cases.manage_ocr_engines import ManageOcrEnginesUseCase
from domain.exceptions.business_exceptions import EngineBusyException, UnknownEngineException

router = APIRouter(prefix="/engines", tags=["OCR engines"])


class InstallRequest(BaseModel):
    engines: List[str] = Field(min_length=1)


@router.get("", response_model=OcrEnginesDTO)
async def list_engines(use_case: ManageOcrEnginesUseCase = Depends(get_manage_ocr_engines_use_case)):
    return use_case.overview()


@router.post("/install", response_model=OcrEnginesDTO, status_code=202)
async def install_engines(
    request: InstallRequest,
    use_case: ManageOcrEnginesUseCase = Depends(get_manage_ocr_engines_use_case),
):
    """Starts the download; also tries a failed one again."""
    try:
        return await use_case.install(request.engines)
    except UnknownEngineException as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except EngineBusyException as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.delete("/{engine}", response_model=OcrEnginesDTO)
async def remove_engine(
    engine: str, use_case: ManageOcrEnginesUseCase = Depends(get_manage_ocr_engines_use_case)
):
    """Answers once the engine is deleted. 409: it is reading a document."""
    try:
        return await use_case.remove(engine)
    except UnknownEngineException as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except EngineBusyException as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error)) from error
