from typing import Sequence

from application.dto.engine_dto import OcrEnginesDTO
from domain.interfaces import IOCREngines


class ManageOcrEnginesUseCase:
    """Installs and removes the OCR engines the user chooses."""

    def __init__(self, engines: IOCREngines):
        self.engines = engines

    def overview(self) -> OcrEnginesDTO:
        return OcrEnginesDTO.from_domain(self.engines.overview())

    async def install(self, engines: Sequence[str]) -> OcrEnginesDTO:
        await self.engines.install(engines)
        return self.overview()

    async def remove(self, engine: str) -> OcrEnginesDTO:
        await self.engines.remove(engine)
        return self.overview()
