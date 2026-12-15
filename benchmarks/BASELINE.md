# Baseline (Aşama 0)

Aşama 1 ve sonrasındaki her değişiklik bu sayılarla karşılaştırılır.
Komutlar ve aşama tanımları için bkz. [README.md](README.md).

## 1. OCR olmadan (`--no-ocr`)

- Tarih: 2026-12-13, commit `c9144ff`
- Ortam: Windows 11, 12 çekirdek, 17.1 GB RAM, Python 3.15.2, GPU yok
- Girdi: `make_sample_pdf.py` ile üretilen sentetik PDF'ler (seed 42)

| Senaryo | Toplam | Hız | Tepe RSS | rasterize ort. | db.get_by_id ort. / maks | db toplam |
|---|---:|---:|---:|---:|---:|---:|
| 20 sayfa, 2 worker (üretim ayarı) | 2.61 s | 459 sayfa/dk | 138 MB | 197 ms | 4.5 / 16.6 ms | 0.93 s |
| 20 sayfa, 1 worker | 3.58 s | 335 sayfa/dk | 113 MB | 153 ms | 3.5 / 14.3 ms | 0.45 s |
| 200 sayfa, 2 worker | 37.73 s | 318 sayfa/dk | 244 MB | 244 ms | **24.5 / 94.9 ms** | **18.93 s** |

Okuma:
- **DB maliyeti sayfa sayısının karesiyle büyüyor (E6).** Sayfa başına 3 `get_by_id` çağrısı
  yapılıyor ve her biri belgenin tüm sayfalarını (layout JSON dahil) okuyor. 20 → 200 sayfada
  çağrı başı ortalama 4.5 → 24.5 ms; 200 sayfada toplam DB süresi 18.9 s (601 okuma).
- **SQLite çağrıları senkron ve event loop'u blokluyor.** DB süresi diğer worker'ı da durduruyor;
  200 sayfada hız 459 → 318 sayfa/dk düşüyor. OCR açıkken bu bekleme GPU'nun boşta kalması demek.
- Rasterize (scale=3 render + PNG yazma) sayfa başına 150–250 ms. `asyncio.to_thread` ile
  çalıştığı için OCR ile örtüşebilir; ama gereksiz PNG encode/decode (Aşama 5) burada görünüyor.

## 2. Surya OCR ile

**Henüz ölçülmedi.** Makineye AMD Radeon RX 9060 XT (16 GB) takıldı; GPU ortamı `backend/venv-gpu`
(Python 3.12 + ROCm PyTorch, kurulum için bkz. `backend/requirements-rocm.txt`).

```powershell
backend\venv\Scripts\python.exe benchmarks\make_sample_pdf.py --pages 20
backend\venv-gpu\Scripts\python.exe benchmarks\run_benchmark.py benchmarks\samples\sample_20.pdf --label gpu-c2
backend\venv-gpu\Scripts\python.exe benchmarks\run_benchmark.py benchmarks\samples\sample_20.pdf --concurrency 1 --label gpu-c1
backend\venv-gpu\Scripts\python.exe benchmarks\run_benchmark.py benchmarks\samples\sample_200.pdf --label gpu-200
```

Sonuçlar `benchmarks/results/` altına yazılır; özet tablo bu bölüme eklenmeli. Doldurulacak tablo:

| Senaryo | Toplam | Hız | Model yükleme | Tepe VRAM | det_rec ort. | layout ort. | rasterize ort. | db toplam |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 20 sayfa, 2 worker | | | | | | | | |
| 20 sayfa, 1 worker | | | | | | | | |
| 200 sayfa, 2 worker | | | | | | | | |
