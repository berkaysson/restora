"""Benchmark için deterministik, taranmış kitap sayfasına benzeyen PDF üretir.

Telifli içerik yoktur: metin sabit bir tohumla rastgele Türkçe kelimelerden oluşur.
Sayfalar sırayla tek sütun ve iki sütun düzenindedir; başlık, paragraf ve sayfa
numarası içerir. Görüntüler 150 DPI A4'tür (gerçek taramalara yakın).

Kullanım (repo kökünden):
    backend/venv/Scripts/python.exe benchmarks/make_sample_pdf.py --pages 20
    backend/venv/Scripts/python.exe benchmarks/make_sample_pdf.py --pages 200
"""

import argparse
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DPI = 150
PAGE_SIZE = (1240, 1754)  # A4 @ 150 DPI
MARGIN = 110
WORDS = (
    "kitap sayfa şövalye yol krallık zaman ışık gölge kale nehir orman taş rüzgâr "
    "akşam sabah yolcu hikâye kılıç kalkan ateş deniz dağ köprü kapı pencere sessiz "
    "uzun eski yeni büyük küçük karanlık aydınlık geçti gördü söyledi düşündü bekledi "
    "ve ama çünkü sonra önce ile için gibi kadar artık hâlâ belki hiç her bir"
).split()


def _font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def _sentence(rng: random.Random) -> str:
    words = [rng.choice(WORDS) for _ in range(rng.randint(6, 16))]
    return " ".join(words).capitalize() + "."


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, width: int) -> list:
    lines, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= width:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _render_page(number: int, rng: random.Random) -> Image.Image:
    image = Image.new("RGB", PAGE_SIZE, (250, 248, 242))
    draw = ImageDraw.Draw(image)
    body, title = _font(26), _font(44)
    line_height = 38
    columns = 2 if number % 2 == 0 else 1
    gutter = 50
    col_width = (PAGE_SIZE[0] - 2 * MARGIN - (columns - 1) * gutter) // columns

    y = MARGIN
    if number % 5 == 1:
        draw.text((MARGIN, y), f"Bölüm {number // 5 + 1}", font=title, fill=(20, 20, 20))
        y += 90

    for column in range(columns):
        x = MARGIN + column * (col_width + gutter)
        cy = y
        while cy < PAGE_SIZE[1] - MARGIN - 2 * line_height:
            paragraph = " ".join(_sentence(rng) for _ in range(rng.randint(2, 5)))
            for line in _wrap(draw, paragraph, body, col_width):
                if cy >= PAGE_SIZE[1] - MARGIN - 2 * line_height:
                    break
                draw.text((x, cy), line, font=body, fill=(25, 25, 25))
                cy += line_height
            cy += line_height // 2

    draw.text((PAGE_SIZE[0] // 2, PAGE_SIZE[1] - MARGIN), str(number), font=body, fill=(40, 40, 40))
    return image


def main() -> int:
    parser = argparse.ArgumentParser(description="Sentetik benchmark PDF'i üretir.")
    parser.add_argument("--pages", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    out = args.out or Path(__file__).resolve().parent / "samples" / f"sample_{args.pages}.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)

    rng = random.Random(args.seed)
    pages = [_render_page(n, rng) for n in range(1, args.pages + 1)]
    pages[0].save(out, "PDF", resolution=DPI, save_all=True, append_images=pages[1:])
    print(f"{args.pages} sayfa -> {out} ({out.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
