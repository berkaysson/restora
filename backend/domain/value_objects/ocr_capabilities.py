from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class OcrCapabilities:
    """What the OCR engine offers; the host sizes its work by it."""

    engine: str
    engine_version: Optional[str]
    #: Most pages the engine reads in one model call.
    max_batch: int
    #: e.g. "cuda: AMD Radeon RX 9060 XT" or "cpu"; None while unknown.
    device: Optional[str]
    #: Languages the host may choose between; None: no choice, any script is read.
    languages: Optional[Tuple[str, ...]] = None

    @property
    def pages_in_flight(self) -> int:
        """Pages to keep in flight so the engine never waits: while one batch
        is being read, the next batch's pages are being rasterized."""
        return 2 * self.max_batch
