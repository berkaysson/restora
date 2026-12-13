# Aşama 1 ilerleme kaydı

Her adımın ölçülen etkisi. Referans: [BASELINE.md](BASELINE.md). Tüm ölçümler `--no-ocr`,
aynı makine (Windows 11, 12 çekirdek, GPU yok). Tek çalıştırmalar ±%5 gürültü içerir;
etkisi küçük adımlar A/B (önceki commit ile art arda, 3'er çalıştırma) olarak ölçülür.

| Adım | Commit | Senaryo | Önce | Sonra | Sonuç |
|---|---|---|---:|---:|---|
| 1. E12 foreign keys | `5673381` | — | — | — | Doğruluk düzeltmesi; performans ölçülmedi |
| 2. E7 WAL + synchronous=NORMAL | `64b1438` | 200 sayfa, 2 worker, A/B ×3 | 39.41 s | 39.32 s | **Ölçülebilir fark yok** |
| 3. E6 hedefli sorgular | (bu commit) | 200 sayfa, 2 worker, A/B ×3 | 37.49 s (320 sayfa/dk) | 26.31 s (456 sayfa/dk) | **%30 daha hızlı**; DB toplamı 20.1 s → 7.2 s |
| | | 20 sayfa, 2 worker, A/B ×3 | 2.76 s | 2.71 s | Fark yok (beklenen: küçük belgede tam okuma zaten ucuzdu) |

## Notlar

### 2. adım (WAL)
- DB süresinin ~%80'i `get_by_id` okumalarında (her çağrı tüm sayfaların layout JSON'unu
  okuyup parse ediyor). Bu maliyet journal modundan bağımsız; WAL onu düşürmüyor.
- Yazmalar (`save_page`, `update_document_progress`) bu makinede zaten ucuz (fsync ucuz SSD).
- WAL yine de tutuldu: API okumaları (frontend'in ilerleme sorguları) ile worker yazmaları
  birbirini beklemesin diye. Bu benchmark eşzamanlı okuyucu içermediği için o kazanç burada
  görünmez. 4. adımda (E14) DB çağrıları thread'e taşındığında okuma/yazma gerçekten eşzamanlı olacak.
- Asıl DB kazancı 3. adımdan (E6, hedefli sorgular) bekleniyor.

### 3. adım (hedefli sorgular)
- Sayfa başına DB maliyeti artık doküman boyutundan bağımsız: eskiden 200 sayfada
  `get_by_id` çağrı başı ort. 24.5 ms (maks. 95 ms) iken artık `get_summary` 3.2 ms,
  `get_page` 2.7 ms, `count_completed_pages` 2.3 ms.
- Hedef (200 sayfada DB toplamı < 3 s) **tutmadı: 7.2 s.** Kalan maliyet sorguların kendisi
  değil, çağrı başına sabit yük: sayfa başına 9 çağrı × 200 sayfa = 1800 çağrı, her biri yeni
  bir SQLite bağlantısı açıp pragma ayarlıyor ve kapatıyor (~2–3 ms). Bu, 4. adımın (E14)
  konusu: tek, uzun ömürlü bir DB bağlantısı/thread'i.
- OCR'sız modda duvar saatinin çoğu artık rasterize'da (sayfa başı ~155–210 ms).
