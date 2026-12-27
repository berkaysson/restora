from dataclasses import dataclass
from typing import Literal, Optional

OcrEngineState = Literal["downloading", "starting", "ready", "stopped"]


@dataclass(frozen=True)
class OcrEngineStatus:
    """Whether the OCR engine can read pages now, and on what hardware."""

    state: OcrEngineState
    #: As in OcrCapabilities.device; None unless ready.
    device: Optional[str] = None
    #: While downloading: what (the OCR program itself or its models)...
    download: Optional[Literal["engine", "models"]] = None
    #: ...and how much of it is there, in whole percent.
    progress: Optional[int] = None

    @property
    def accelerator(self) -> Optional[Literal["cpu", "gpu"]]:
        if self.device is None:
            return None
        return "cpu" if self.device.partition(":")[0] == "cpu" else "gpu"

    @property
    def device_name(self) -> Optional[str]:
        """Hardware name without the runtime prefix, e.g. "AMD Radeon RX 9060 XT"."""
        if self.device is None:
            return None
        return self.device.partition(":")[2].strip() or None
