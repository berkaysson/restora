from typing import List, Literal, Optional

from pydantic import BaseModel

from domain.value_objects.ocr_engine_choice import (
    OcrEngineError,
    OcrEngineInstallState,
    OcrEngineOverview,
)
from domain.value_objects.ocr_engine_status import OcrEngineStatus


class OcrEngineOptionDTO(BaseModel):
    """One engine in the UI's lists."""

    id: str
    state: OcrEngineInstallState
    download_size: int
    recommended: bool
    removable: bool
    progress: Optional[int] = None
    error: Optional[OcrEngineError] = None
    error_detail: Optional[str] = None


class OcrEnginesDTO(BaseModel):
    engines: List[OcrEngineOptionDTO]
    selected: Optional[str] = None

    @classmethod
    def from_domain(cls, overview: OcrEngineOverview) -> "OcrEnginesDTO":
        return cls(
            engines=[OcrEngineOptionDTO(**vars(option)) for option in overview.options],
            selected=overview.selected,
        )


class OcrEngineStatusDTO(BaseModel):
    """OCR engine state shown in the UI."""

    state: Literal["downloading", "starting", "ready", "stopped"]
    accelerator: Optional[Literal["cpu", "gpu"]]
    device_name: Optional[str]
    download: Optional[Literal["engine", "models"]] = None
    progress: Optional[int] = None
    #: The engines the user can choose between, and the last choice.
    engines: List[OcrEngineOptionDTO] = []
    selected: Optional[str] = None

    @classmethod
    def from_domain(
        cls, status: OcrEngineStatus, overview: OcrEngineOverview
    ) -> "OcrEngineStatusDTO":
        choice = OcrEnginesDTO.from_domain(overview)
        return cls(
            state=status.state,
            accelerator=status.accelerator,
            device_name=status.device_name,
            download=status.download,
            progress=status.progress,
            engines=choice.engines,
            selected=choice.selected,
        )
