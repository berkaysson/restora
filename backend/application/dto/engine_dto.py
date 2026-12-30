from dataclasses import asdict
from typing import Literal, Optional

from pydantic import BaseModel

from domain.value_objects.ocr_engine_status import OcrEngineStatus


class OcrSetupDTO(BaseModel):
    """What the first start has to download."""

    total_bytes: int
    done_bytes: int
    disk_bytes: int
    gpu: bool
    error: Optional[Literal["network", "space", "damaged", "other"]] = None
    error_detail: Optional[str] = None


class OcrEngineStatusDTO(BaseModel):
    """OCR engine state shown in the UI."""

    state: Literal["setup_required", "downloading", "starting", "ready", "stopped"]
    accelerator: Optional[Literal["cpu", "gpu"]]
    device_name: Optional[str]
    download: Optional[Literal["engine", "models"]] = None
    progress: Optional[int] = None
    setup: Optional[OcrSetupDTO] = None

    @classmethod
    def from_domain(cls, status: OcrEngineStatus) -> "OcrEngineStatusDTO":
        return cls(
            state=status.state,
            accelerator=status.accelerator,
            device_name=status.device_name,
            download=status.download,
            progress=status.progress,
            setup=OcrSetupDTO(**asdict(status.setup)) if status.setup else None,
        )
