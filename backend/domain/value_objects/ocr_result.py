from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional

@dataclass(frozen=True)
class LayoutData:
    """Sayfa düzeni ve koordinat bilgilerini taşıyan Value Object."""
    width: int
    height: int
    blocks: List[Dict[str, Any]] = field(default_factory=list)
    lines: List[Dict[str, Any]] = field(default_factory=list)

@dataclass(frozen=True)
class OCRResult:
    """OCR işlem sonucunu taşıyan Value Object."""
    text: str
    confidence: float
    processing_time: float


def average_line_confidence(lines: List[Dict[str, Any]]) -> float:
    """Satır confidence'larının ortalaması; sayfanın confidence'ı budur.

    Sayısal confidence'ı olmayan satırlar atlanır. Hiç satır yoksa (boş ya da
    yalnızca resim içeren sayfa) 0.0 döner.
    """
    values = [
        float(line["confidence"])
        for line in lines
        if isinstance(line.get("confidence"), (int, float))
        and not isinstance(line.get("confidence"), bool)
    ]
    return sum(values) / len(values) if values else 0.0
