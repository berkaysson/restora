from dataclasses import dataclass
from typing import Literal, Optional, Tuple

#: "accurate" is Surya, "fast" the ONNX worker; the UI shows only these words.
OcrEngineId = Literal["accurate", "fast"]

OcrEngineInstallState = Literal["absent", "installing", "installed", "failed", "removing"]

OcrEngineError = Literal["network", "space", "damaged", "other"]


@dataclass(frozen=True)
class OcrEngineOption:
    """One engine the user can install, use and remove."""

    id: str
    state: OcrEngineInstallState
    #: Bytes to download for the program and its models.
    download_size: int
    #: The best first choice on this computer.
    recommended: bool
    #: False in development, where the engines come from the repository.
    removable: bool
    #: While installing: percent of everything to download; None: not known yet.
    progress: Optional[int] = None
    #: Why it is "failed": for the user, and in detail.
    error: Optional[OcrEngineError] = None
    error_detail: Optional[str] = None


@dataclass(frozen=True)
class OcrEngineOverview:
    options: Tuple[OcrEngineOption, ...]
    #: The engine for the next document unless the user says otherwise.
    selected: Optional[str]
