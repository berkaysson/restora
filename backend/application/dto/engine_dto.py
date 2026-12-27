from typing import Literal, Optional

from pydantic import BaseModel

from domain.value_objects.ocr_engine_status import OcrEngineStatus


class OcrEngineStatusDTO(BaseModel):
    """OCR engine state shown in the UI."""

    state: Literal["starting", "ready", "stopped"]
    accelerator: Optional[Literal["cpu", "gpu"]]
    device_name: Optional[str]

    @classmethod
    def from_domain(cls, status: OcrEngineStatus) -> "OcrEngineStatusDTO":
        return cls(
            state=status.state,
            accelerator=status.accelerator,
            device_name=status.device_name,
        )
