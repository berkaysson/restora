# Aşama 1 ilerleme kaydı

Her adımın ölçülen etkisi. Referans: [BASELINE.md](BASELINE.md). Tüm ölçümler `--no-ocr`,
aynı makine (Windows 11, 12 çekirdek, GPU yok). Tek çalıştırmalar ±%5 gürültü içerir;
etkisi küçük adımlar A/B (önceki commit ile art arda, 3'er çalıştırma) olarak ölçülür.

| Adım | Commit | Senaryo | Önce | Sonra | Sonuç |
|---|---|---|---:|---:|---|
| 1. E12 foreign keys | `5673381` | — | — | — | Doğruluk düzeltmesi; performans ölçülmedi |
| 2. E7 WAL + synchronous=NORMAL | (bu commit) | 200 sayfa, 2 worker, A/B ×3 | 39.41 s | 39.32 s | **Ölçülebilir fark yok** |

## Notlar

### 2. adım (WAL)
- DB süresinin ~%80'i `get_by_id` okumalarında (her çağrı tüm sayfaların layout JSON'unu
  okuyup parse ediyor). Bu maliyet journal modundan bağımsız; WAL onu düşürmüyor.
- Yazmalar (`save_page`, `update_document_progress`) bu makinede zaten ucuz (fsync ucuz SSD).
- WAL yine de tutuldu: API okumaları (frontend'in ilerleme sorguları) ile worker yazmaları
  birbirini beklemesin diye. Bu benchmark eşzamanlı okuyucu içermediği için o kazanç burada
  görünmez. 4. adımda (E14) DB çağrıları thread'e taşındığında okuma/yazma gerçekten eşzamanlı olacak.
- Asıl DB kazancı 3. adımdan (E6, hedefli sorgular) bekleniyor.
