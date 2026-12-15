import sys
from pathlib import Path
from typing import Tuple

from domain.interfaces import IOCREngine
from domain.value_objects.ocr_result import OCRResult, LayoutData, average_line_confidence
from infrastructure.exceptions import OCREngineException

# Geçici (Aşama 2.2 → 2.3): OCR kodu workers/surya/restora_surya altına taşındı
# ama backend onu hâlâ kendi sürecinde çalıştırıyor. 2.3'te WorkerOcrEngine
# worker'ı ayrı süreç olarak başlatınca bu import ve sys.path satırı kalkar.
_WORKER_DIR = Path(__file__).resolve().parents[3] / "workers" / "surya"
if str(_WORKER_DIR) not in sys.path:
    sys.path.insert(0, str(_WORKER_DIR))

from restora_surya import models as surya_models  # noqa: E402
from restora_surya.ocr import OCR_BATCH_SIZE, run_ocr  # noqa: E402


class SuryaOCREngine(IOCREngine):
    """Surya kütüphanesini kullanarak IOCREngine arayüzünü uygular."""

    #: Surya'ya tek seferde verilen sayfa sayısı (bkz. restora_surya.ocr).
    batch_size = OCR_BATCH_SIZE

    #: Kuyruğun GPU'yu dolu tutması için gereken eşzamanlı sayfa sayısı: bir batch
    #: GPU'dayken bir sonraki batch'in sayfaları rasterize edilip hazır bekler.
    #: Batch 1 iken 2 (eski üretim ayarı).
    pipeline_workers = 2 * OCR_BATCH_SIZE

    @staticmethod
    def load_models() -> bool:
        """Surya modellerini yükler (bir kez; uzun sürer, thread'de çağrılmalı)."""
        return surya_models.load_models()

    async def process_page(self, image_path: str) -> Tuple[str, OCRResult, LayoutData]:
        """
        Bir sayfayı OCR işleminden geçirir ve Domain nesnelerine dönüştürür.
        """
        try:
            # Girdi her zaman sayfa görüntüsü: PDF'i ProcessPageUseCase rasterize ediyor.
            text, layout_dict = await run_ocr(image_path)

            lines = layout_dict.get("text_lines", [])

            # Sayfa confidence'ı = Surya satır confidence'larının ortalaması.
            # processing_time burada bilinmiyor; ProcessPageUseCase ölçüp doldurur.
            ocr_result = OCRResult(
                text=text,
                confidence=average_line_confidence(lines),
                processing_time=0.0,
            )

            # LayoutData nesnesine paketleme
            layout_data = LayoutData(
                width=layout_dict.get("width", 0),
                height=layout_dict.get("height", 0),
                blocks=layout_dict.get("layout_blocks", []),
                lines=lines
            )

            return image_path, ocr_result, layout_data

        except Exception as e:
            raise OCREngineException(f"OCR processing failed: {str(e)}")
