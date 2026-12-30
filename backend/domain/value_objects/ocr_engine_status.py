from dataclasses import dataclass
from typing import Literal, Optional

OcrEngineState = Literal["setup_required", "downloading", "starting", "ready", "stopped"]
OcrSetupError = Literal["network", "space", "damaged", "other"]


@dataclass(frozen=True)
class OcrSetup:
    """What has to be downloaded before OCR works; nothing is without the user's yes."""

    #: Size of the whole download, and how much of it is there already.
    total_bytes: int
    done_bytes: int
    #: Free disk space it needs from here on.
    disk_bytes: int
    #: Whether OCR will run on the graphics card; else on the (slow) processor.
    gpu: bool
    #: Why the last try failed: for the user, and in detail.
    error: Optional[OcrSetupError] = None
    error_detail: Optional[str] = None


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
    #: Until OCR has been set up. "setup_required" waits for the user.
    setup: Optional[OcrSetup] = None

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
