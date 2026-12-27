# Aşama 1 ilerleme kaydı

Her adımın ölçülen etkisi. Referans: [BASELINE.md](BASELINE.md). Tüm ölçümler `--no-ocr`,
aynı makine (Windows 11, 12 çekirdek, GPU yok). Tek çalıştırmalar ±%5 gürültü içerir;
etkisi küçük adımlar A/B (önceki commit ile art arda, 3'er çalıştırma) olarak ölçülür.

| Adım | Commit | Senaryo | Önce | Sonra | Sonuç |
|---|---|---|---:|---:|---|
| 1. E12 foreign keys | `11d6e38` | — | — | — | Doğruluk düzeltmesi; performans ölçülmedi |
| 2. E7 WAL + synchronous=NORMAL | `0e2a47e` | 200 sayfa, 2 worker, A/B ×3 | 39.41 s | 39.32 s | **Ölçülebilir fark yok** |
| 3. E6 hedefli sorgular | `61d78b1` | 200 sayfa, 2 worker, A/B ×3 | 37.49 s (320 sayfa/dk) | 26.31 s (456 sayfa/dk) | **%30 daha hızlı**; DB toplamı 20.1 s → 7.2 s |
| | | 20 sayfa, 2 worker, A/B ×3 | 2.76 s | 2.71 s | Fark yok (beklenen: küçük belgede tam okuma zaten ucuzdu) |
| E16 PDFium kilidi (düzeltme) | `0bf800e` | 200 sayfa, 2 worker, A/B ×3 | 25.93 s | 33.57 s | **%30 daha yavaş**, ama yarış durumu kapandı (aşağıya bkz.) |
| 4a. Kalıcı DB bağlantısı | `747c671` | 200 sayfa, 2 worker, A/B ×3 | 33.46 s | 32.24 s | DB sıcak yol 6.88 s → 0.32 s (**-%95**); toplam -%4 |
| | | 20 sayfa, 2 worker, A/B ×3 | 3.38 s | 3.26 s | DB 0.71 s → 0.05 s |
| 5. E13 kuyruk iptal sayacı | `ec1a0af` | — | — | — | Doğruluk düzeltmesi; yalnızca iptal anında çalışır, performans ölçülmedi |
| 6. E1–E3 katman ayrımı | (bu commit) | 200 sayfa, 2 worker, A/B ×3 | 31.95 s | 32.05 s | **Fark yok** (yapısal değişiklik; beklenen) |
| | | 20 sayfa, 2 worker, A/B ×3 | 3.15 s | 3.24 s | Fark gürültü içinde (~90 ms) |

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

### E16 (PDFium kilidi)
- 4a ölçülürken bulundu: PDFium thread-safe değil. İki worker aynı anda rasterize edince
  "Data format error" ile bozuluyor ve süreçteki sonraki tüm yüklemeler de başarısız oluyor.
  Üretimdeki rasterize fonksiyonuyla, DB olmadan yeniden üretildi: kilitsiz 3 denemede
  19 / 31 / 161 sayfa hata; kilitli 0 / 0.
- Eskiden yavaş DB çağrıları worker'ları istemeden birbirinden ayırdığı için nadiren
  tetikleniyordu; DB hızlandıkça (4a) neredeyse her çalıştırmada tetiklendi.
- Kilit tüm rasterize'ı (render + PNG yazma) seri hale getirdiği için OCR'sız modda %30 maliyet var.
  Ölçüm: kilit içindeki ~165 ms'nin yalnızca ~29 ms'si PDFium (aç + render + kopya), ~136 ms'si
  PNG yazma. PNG yazmayı kilit dışına almak bu maliyeti büyük ölçüde geri almalı.

### 4a (kalıcı bağlantı)
- Her çağrıda bağlantı açma/kapama yükü kalktı; DB sıcak yol maliyeti neredeyse sıfır.
- Toplam süredeki kazanç küçük (%4), çünkü OCR'sız modda darboğaz artık seri rasterize
  (200 × ~160 ms ≈ 32 s).

### 5. adım (E13 kuyruk iptal sayacı)
- `cancel_job` kuyruğu boşaltırken artık aldığı her öğe için `task_done` çağırıyor; başka işlere
  ait öğeler `put` ile geri konunca sayaç yeniden artıyor. Bitmemiş iş sayacı kuyruktaki öğe
  sayısına eşit kalıyor, `queue.join()` dönebiliyor.
- Kalan son `xfail` testi normal teste döndü: 1129 test geçiyor, xfail yok.

### 6. adım (E1–E3 katman ayrımı)
- `IPageRasterizer` (domain) + `PdfiumRasterizer` (`infrastructure/pdf/`); `PDFIUM_LOCK` buraya
  taşındı, `engine/preprocessor.py` aynı kilidi import ediyor (tek kilit testle korunuyor).
- `IFileStorage.get_page_image_path` eklendi; `ProcessPageUseCase`'teki `isinstance` kontrolü ve
  geçici dosya + taşıma kalktı: sayfa doğrudan `pages/page_001.png` yoluna yazılıyor.
- `ILogger` ProcessPage, Cancel, Delete ve Reprocess use case'lerine enjekte ediliyor; Upload sayfa
  sayısını rasterizer'dan alıyor. `application/` artık yalnızca `domain`'e bağımlı
  (`tests/application/test_layering.py` bunu koruyor). Testler: 1143 geçiyor.
- Benchmark betiği yeni kablolamaya uyarlandı (`rasterize` artık `PdfiumRasterizer.rasterize_page`).

### 10a. adım (ROCm verimli attention)
- AMD'de PyTorch, verimli attention çekirdeklerini (AOTriton) "deneysel" sayıp kapalı tutuyor ve yavaş
  math yoluna düşüyor. `engine/gpu_env.py` modeller yüklenmeden `TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL=1`
  ayarlıyor (kullanıcı değeri varsa dokunmuyor; CUDA/CPU'da etkisiz).
- RX 9060 XT, 1 worker, ısınmış:

| Girdi | Sayfa ort. önce → sonra | p50 | det_rec ort. | layout ort. | Tepe VRAM |
|---|---:|---:|---:|---:|---:|
| Gerçek kitap, 4 sayfa | 16.9 s → **7.0 s** (2.4×) | 17.7 → 5.1 s | 12.0 → 6.1 s | 4.7 → 0.7 s | 6.1 → 3.7 GB |
| Sentetik `sample_20`, 5 sayfa | 18.4 s → 13.0 s (1.4×) | 18.0 → 12.1 s | 15.8 → 11.6 s | 2.2 → 0.9 s | 7.6 → 4.2 GB |

- Çıktı: gerçek sayfalarda 509 kelimeden 1'i farklı ("aittir" → "alttir"), 37 layout bloğundan 1'inin
  etiketi farklı (kapakta PageHeader → SectionHeader), satır sayıları aynı. Sayısal yol değiştiği için
  beklenen düzeyde. Sentetik örnekteki farklar yalnızca fontun çizemediği Türkçe harf kutucuklarında.
- Kod yoluyla (ortam değişkeni verilmeden) tekrar ölçüldü: 6.97 s/sayfa, 3.7 GB; uyarı kayboldu.
- Sentetik örnek gerçek sayfalardan daha yavaş (satır başına daha çok kutucuk/çöp karakter); A/B'de
  mümkünse gerçek sayfalar da ölçülmeli.

### 10b. adım (E5: tek GPU kapısı + batch) — batch varsayılan olarak kapalı
- `engine/batcher.py` (`GpuBatcher`): GPU'ya tek kapı; bekleyen sayfalar en fazla `max_batch` kadar
  tek Surya çağrısında işlenir. Arka plan görevi yok, her yeni event loop'ta kendi kilidini kurar,
  iptal edilen sayfa batch'ten düşer, başlamış batch her durumda biter ve GPU'yu bırakır.
  `run_ocr` artık `_ocr_lock` yerine bunu kullanıyor; sonraki işleme ve hata metinleri aynı.
- Batch boyutu `RESTORA_OCR_BATCH_SIZE` (varsayılan **1**); kuyruk `2 × batch` worker (varsayılan 2,
  eskisiyle aynı).
- Ön deneme (aynı 4 gerçek sayfa, ısınmış): batch 4 sayfa başına 2.41 s, tek tek 3.64 s. Ama aynı
  batch'in ilk çalışması 48 s.
- A/B, 12 gerçek sayfa (eski: tek sayfa + 2 worker; yeni: batch 4 + 8 worker):

| Girdi | Eski | Batch 4 |
|---|---:|---:|
| Kitap A, ilk koşu | 89.8 s | 118.1 s |
| Kitap A, tekrar | 52.6 s | 43.6 s (%17) |
| Kitap B, hiç görülmemiş | **61.0 s** | 143.6 s (2.4× yavaş) |

- Neden: ROCm her yeni tensör şeklinde çekirdeği ilk kez derliyor/seçiyor ve diske önbelleğe alıyor.
  Tek sayfa yolunda şekil sayısı az, önbellek yeni belgelere de genelleşiyor; batch'te şekil
  sayfaların birleşimine bağlı, yeni belgede neredeyse her batch bu maliyeti ödüyor (layout batch
  başına ~12 s, tek sayfada ~0.5 s). Isınmış kazanç da %30 hedefinin altında.
- Karar (kullanıcı, 2026-12-15): batcher kalıyor, batch 1. CUDA'da ya da şekiller sabit boyutlara
  yuvarlandığında (Aşama 5) yeniden ölçülecek.
- Batch 1 kontrolü: Kitap B 12 sayfa 38.7 s (ısınmış önbellekle; gerileme yok). Testler 1188.
- **Yan bulgu: ilk koşu maliyeti.** Eski kod da yeni içerikte ilk koşuda belirgin yavaş (Kitap A
  89.8 → 52.6 s). Yeni kurulumda ilk belgeler yavaş olacak; Aşama 3'te açılışta kısa bir ısınma
  koşusu düşünülmeli.

### 3.3 denemesi: OCR worker'ı PyInstaller ile paketleme (2026-12-27, RX 9060 XT)
- Deneme paketi repo dışında üretildi; tarif sonra `workers/surya/surya-worker.spec` oldu (aynı boyut).

| | `venv-gpu` | `surya-worker` paketi |
|---|---:|---:|
| Boyut | 4959 MB | 2461 MB (LZMA tahmini 874 MB) |
| Model yükleme | 8.8 / 12.7 s | 13.1 / 9.0 s |
| Süreçte ilk sayfa (iki farklı sayfa) | 29.6 / 23.7 s | 27.3 / 27.3 s |
| Isınmış sayfa (aynı iki sayfa) | 8.0 / 6.4 s | 8.0 / 5.6–6.2 s |

- Metin üç görüntüde birebir aynı (iki sayfa + hiç görülmemiş boyutta bir kırpma). Paket
  `venv-gpu`'dan ya da kurulu Python'dan DLL yüklemiyor. Başka bir makinede denenmedi.
- Boyutu yarıya indiren: `_rocm_sdk_core/lib/llvm` (2.1 GB derleyici exe'si). OCR bunları
  kullanmıyor; yeni şekiller `amd_comgr.dll` ile süreç içinde derleniyor.
- PyInstaller'ın kaçırdıkları, spec'te elle eklenmeli: `_rocm_sdk_core` ve `_rocm_sdk_libraries`
  ağaçları (`.kpack` dahil), torch'un `aotriton.images` ve `.kpack` klasörleri, ROCm/torch/surya
  paket metadata'sı, torchvision'ın `.pyd` dosyaları (yoksa Surya import edilemiyor).
- İlk sayfa maliyeti (~25 s) her açılışta yeniden ödeniyor, yalnızca yeni kurulumda değil:
  aynı şekli yeni bir süreç yine 23.7 s'de işledi. Açılıştaki ısınma koşusu bu yüzden önemli.
- Paket yalnızca gfx1200 kartlar için; NVIDIA/CPU ayrı paket ister.

### 3.5: açılışta GPU ısınması (2026-12-27, RX 9060 XT)
- İlk sayfadaki beklemenin 13–17 s'si tespit modelinin ilk çağrısı; bunun ~10 s'si süreçteki ilk
  konvolüsyon (MIOpen açılışı). `AMD_COMGR_CACHE` fark ettirmedi.
- Worker, modeller yüklenince 6 satırlık bir A4 örneği okuyor (yalnızca GPU'da, ~19 s, arka planda).

| İlk gerçek sayfa | Süre |
|---|---:|
| Isınma yok | 22.8 s |
| Boş sayfayla ısınma | 4.6 s |
| 6 satırlı sayfayla ısınma | 4.2 s |
| Uygulanan hâli: hemen istenen sayfa / 25 s sonra istenen sayfa | 23.3 s / 4.4 s |

### 3.6–3.9: indirilen paketler ve kurulum (2026-12-27, RX 9060 XT)

| Paket | İndirme | Diskte |
|---|---:|---:|
| Kurulum dosyası | 24 MB | 64 MB |
| `surya-rocm-gfx1200` (zstd 15) | 951 MB | 2.5 GB |
| `surya-cpu` | 218 MB | 683 MB |
| Surya modelleri | 2.96 GB | 2.96 GB |

- ROCm paketi yerel sunucudan indirme, doğrulama ve açma dahil ~17 s'de kuruldu.
- Oturum başındaki kodla (`88d69c9`) aynı 3 sayfa: metin, satır güveni ve blok etiketleri birebir
  aynı; ısınmış süreler aynı (7.2 / 7.1 / 3.5 s). İlk sayfa 23.5 → 7.3 s (bu sayfa ısınınca 7.2 s).
- CPU paketi iki sayfada GPU ile birebir aynı metni verdi; yoğun sayfa 117 s (GPU 7.1 s), 6.2 GB RAM.
- OCR'sız akış (`--no-ocr`, 20 sayfa, ikişer koşu): sayfa toplamı 6.36 / 6.40 → 6.74 / 6.27 s (fark gürültü).
- pypdfium2 4.30 (`venv-gpu`) ile 5.15 (`venv`, exe) sayfayı çok az farklı çiziyor (piksellerin
  %0.9'u, en çok 3/255): güven puanı üçüncü basamakta oynuyor, metin aynı.
