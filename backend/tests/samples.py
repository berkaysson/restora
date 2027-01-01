"""Testler için küçük, deterministik örnek dosyalar üretir (telifli içerik yok)."""

import io

from PIL import Image, ImageDraw


def make_image(width: int = 200, height: int = 300, label: str = "Restora") -> bytes:
    image = Image.new("RGB", (width, height), "white")
    ImageDraw.Draw(image).text((10, 10), label, fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def make_rotated_jpeg(width: int = 200, height: int = 300) -> bytes:
    """A phone photo: the EXIF orientation tells viewers to turn the pixels."""
    image = Image.new("RGB", (width, height), "white")
    exif = Image.Exif()
    exif[0x0112] = 6
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif)
    return buffer.getvalue()


def make_pdf(pages: int = 3) -> bytes:
    images = []
    for number in range(1, pages + 1):
        image = Image.new("RGB", (200, 300), "white")
        ImageDraw.Draw(image).text((10, 10), f"Sayfa {number}", fill="black")
        images.append(image)
    buffer = io.BytesIO()
    images[0].save(buffer, format="PDF", save_all=True, append_images=images[1:])
    return buffer.getvalue()
