from application.dto.engine_dto import OcrEngineStatusDTO
from domain.interfaces import IOCREngines


class GetOcrEngineStatusUseCase:
    """Tells whether OCR is ready, on what it runs, and which engines there are."""

    def __init__(self, ocr_engine: IOCREngines):
        self.ocr_engine = ocr_engine

    def execute(self) -> OcrEngineStatusDTO:
        return OcrEngineStatusDTO.from_domain(self.ocr_engine.status(), self.ocr_engine.overview())
