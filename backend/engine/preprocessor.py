"""
Image Preprocessing Module.

This module handles file preprocessing before OCR analysis:
- PDF to image conversion using pypdfium2

Sayfa sayımı ve sayfa rasterize işi `infrastructure.pdf.pdfium_rasterizer`
içindeki `PdfiumRasterizer`'a taşındı (IPageRasterizer arayüzünün arkasında).
"""

import pypdfium2 as pdfium
import os
import asyncio
from logger import log_manager

# PDFium thread-safe değildir; süreçteki tüm pypdfium2 çağrıları aynı kilidi paylaşır.
# Aşama 2'de bu modül ayrı OCR worker process'ine taşınınca kendi kilidine sahip olacak.
from infrastructure.pdf.pdfium_rasterizer import PDFIUM_LOCK


async def convert_pdf_to_image(image_path: str) -> str:
    """Convert a PDF file to a high-resolution JPG image."""
    def _convert():
        with PDFIUM_LOCK:
            pdf = pdfium.PdfDocument(image_path)
            page = pdf[0]  # Take first page
            pil_image = page.render(scale=3).to_pil()
            new_image_path = os.path.splitext(image_path)[0] + ".jpg"
            pil_image.save(new_image_path)
            pdf.close()
            return new_image_path

    try:
        await log_manager.log("OCR Engine: converting PDF to image...", "backend")
        new_image_path = await asyncio.to_thread(_convert)
        await log_manager.log(
            f"OCR Engine: PDF converted to {new_image_path}", "backend"
        )
        return new_image_path
    except Exception as e:
        await log_manager.log(f"PDF Conversion Error: {e}", "backend")
        raise e
