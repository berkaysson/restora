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

GPU ölçümleri yalnızca 20 sayfalık örnekle yapılır (kullanıcı kararı, 2026-12-15: her test birkaç
dakikayı geçmesin; 200 sayfa GPU'da ~50 dk sürer). 200 sayfalık örnek yalnızca `--no-ocr` için kalır.

- Tarih: 2026-12-15, commit `c5cab96`
- Ortam: Windows 11, Ryzen 5 5600 (12 iş parçacığı), 16 GB RAM, **AMD Radeon RX 9060 XT 16 GB (gfx1200)**,
  Python 3.12.10, torch 2.15.0+rocm10.2.0, surya-ocr 0.17.1 (`backend/venv-gpu`, bkz. `backend/requirements-rocm.txt`)
- Girdi: `sample_20.pdf` (seed 42)

```powershell
backend\venv\Scripts\python.exe benchmarks\make_sample_pdf.py --pages 20
backend\venv-gpu\Scripts\python.exe benchmarks\run_benchmark.py benchmarks\samples\sample_20.pdf --label gpu-c2
backend\venv-gpu\Scripts\python.exe benchmarks\run_benchmark.py benchmarks\samples\sample_20.pdf --concurrency 1 --label gpu-c1
```

Sonuçlar `benchmarks/results/` altına yazılır (git'e girmez).

| Senaryo | Toplam | Hız | Model yükleme | Tepe VRAM | det_rec ort. | layout ort. | rasterize ort. | db toplam |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 20 sayfa, 2 worker (soğuk, ilk koşu) | 521.9 s | 2.3 sayfa/dk | 21.0 s | 7573 MB | 23 925 ms | 2 137 ms | 550 ms | 0.04 s |
| **10 sayfa, 2 worker (ısınmış)** | 158.3 s | **3.8 sayfa/dk** | 8.4 s | 7573 MB | 13 634 ms | 2 140 ms | 568 ms | 0.02 s |
| **20 sayfa, 1 worker (ısınmış)** | 352.0 s | **3.4 sayfa/dk** | 8.4 s | 7573 MB | 15 033 ms | 2 120 ms | 429 ms | 0.03 s |

Okuma:
- **Süre neredeyse tamamen OCR'da:** `det_rec` sayfa süresinin ~%85'i, `layout` ~%12. DB (E6/E7/E14
  sonrası) ve rasterize önemsiz.
- **2 worker ≈ 1 worker.** OCR `_ocr_lock` ile seri; ikinci worker yalnızca rasterize'ı örtüştürüyor.
  Bu E5'in (tek GPU worker + batch) gerekçesini doğruluyor: hız ancak GPU'ya birden çok sayfa
  birlikte verilerek artar.
- **İlk koşu çok yavaş:** soğuk koşuda `det_rec` ~%60 daha uzun (MIOpen çekirdek derleme/ısınma).
  A/B karşılaştırmalarında iki taraf da ısınmış ölçülmeli (önce kısa bir koşu atılır).
- **Sayfa başına ~14–15 s GPU için yavaş.** PyTorch, AMD'de verimli attention'ın deneysel olduğunu
  ve kapalı olduğunu uyarıyor (`TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL=1`). 10. adımda ayrıca denenmeli.
- VRAM 7.6 GB / 16 GB: batch için yer var.
