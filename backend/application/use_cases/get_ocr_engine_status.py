from application.dto.engine_dto import OcrEngineStatusDTO
from domain.interfaces import IOCREngine


class GetOcrEngineStatusUseCase:
    """Tells whether OCR is ready and whether it runs on the CPU or a GPU."""

    def __init__(self, ocr_engine: IOCREngine):
        self.ocr_engine = ocr_engine

    def execute(self) -> OcrEngineStatusDTO:
        return OcrEngineStatusDTO.from_domain(self.ocr_engine.status())
