from domain.interfaces import IOCREngine


class ApproveOcrSetupUseCase:
    """The user agreed to download the OCR engine and its models."""

    def __init__(self, ocr_engine: IOCREngine):
        self.ocr_engine = ocr_engine

    def execute(self) -> None:
        self.ocr_engine.approve_setup()
