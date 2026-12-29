import asyncio
import os
import threading
from typing import Union

import pypdfium2 as pdfium

from domain.interfaces import ILogger, IPageRasterizer

#: PDFium thread-safe değildir: aynı anda iki thread'den kullanıldığında
#: "Data format error" ile bozulur ve sonraki tüm yüklemeler de başarısız olur.
#: Süreçteki TÜM pypdfium2 çağrıları bu kilidi tutarak yapılmalıdır
#: (engine/preprocessor.py da aynı kilidi kullanır).
PDFIUM_LOCK = threading.Lock()


class PdfiumRasterizer(IPageRasterizer):
    """IPageRasterizer'ı pypdfium2 ile uygular; tüm PDFium çağrıları PDFIUM_LOCK altındadır."""

    def __init__(self, logger: ILogger, scale: float = 3):
        self.logger = logger
        self.scale = scale

    def count_pages(self, document: Union[str, bytes]) -> int:
        with PDFIUM_LOCK:
            pdf = pdfium.PdfDocument(document)
            try:
                return len(pdf)
            finally:
                pdf.close()

    async def rasterize_page(self, document_path: str, page_number: int, output_path: str) -> str:
        def _render() -> str:
            with PDFIUM_LOCK:
                pdf = pdfium.PdfDocument(document_path)
                try:
                    if page_number < 1 or page_number > len(pdf):
                        raise ValueError(
                            f"Page {page_number} out of range (PDF has {len(pdf)} pages)"
                        )
                    pil_image = pdf[page_number - 1].render(scale=self.scale).to_pil()
                    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
                    pil_image.save(output_path, "PNG")
                    return output_path
                finally:
                    pdf.close()

        await self.logger.log(f"Rasterizer: Extracting page {page_number} from PDF", "backend")
        try:
            image_path = await asyncio.to_thread(_render)
        except Exception as e:
            await self.logger.log(
                f"Rasterizer: Error extracting page {page_number}: {e}", "backend"
            )
            raise
        await self.logger.log(f"Rasterizer: Saved page {page_number} to {image_path}", "backend")
        return image_path
