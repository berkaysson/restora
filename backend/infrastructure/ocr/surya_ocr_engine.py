from typing import Tuple
from domain.interfaces import IOCREngine
from domain.value_objects.ocr_result import OCRResult, LayoutData, average_line_confidence
from infrastructure.exceptions import OCREngineException

# Mevcut engine modülünü import ediyoruz
from engine.core import process_page as surya_process_page
from engine.ocr import OCR_BATCH_SIZE

class SuryaOCREngine(IOCREngine):
    """Surya kütüphanesini kullanarak IOCREngine arayüzünü uygular."""

    #: Surya'ya tek seferde verilen sayfa sayısı (bkz. engine.ocr).
    batch_size = OCR_BATCH_SIZE

    #: Kuyruğun GPU'yu dolu tutması için gereken eşzamanlı sayfa sayısı: bir batch
    #: GPU'dayken bir sonraki batch'in sayfaları rasterize edilip hazır bekler.
    #: Batch 1 iken 2 (eski üretim ayarı).
    pipeline_workers = 2 * OCR_BATCH_SIZE

    async def process_page(self, image_path: str) -> Tuple[str, OCRResult, LayoutData]:
        """
        Bir sayfayı OCR işleminden geçirir ve Domain nesnelerine dönüştürür.
        """
        try:
            # Mevcut engine mantığını çağırıyoruz
            # image_path (yeni path olabilir PDF ise), text, layout (dict) döner
            processed_image_path, text, layout_dict = await surya_process_page(image_path)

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

            return processed_image_path, ocr_result, layout_data

        except Exception as e:
            raise OCREngineException(f"OCR processing failed: {str(e)}")
