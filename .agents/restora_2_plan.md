# Restora 2.0 Geçiş Planı (Güncel)

> Durum: **Aşama 0, 1 ve 2 tamam** · Branch: `feature/restora-2-phase-1` · Güncelleme: 2026-12-27
> Hedef: Tamamen yerel çalışan, tek kurulum dosyasıyla dağıtılan, OCR motoru ve GPU üreticisinden bağımsız bir Windows masaüstü uygulaması.

## 0. Özet

Hedef mimari değişmedi. **Rust + Tauri 2 + mevcut React + bağımsız OCR worker** olacak; yapı modüler monolit ve ayrı inference process'leri şeklinde kalacak.

Değişen şey **sıralama**. İlk öneri Rust çekirdeğini erken yazmayı içeriyordu. Bu repoda kullanıcının göreceği kazancın büyük kısmı Rust yazmadan alınabiliyor:

| Kazanç | Nereden gelir |
|---|---|
| Hız | GPU'yu doğru beslemek (batch, tek GPU worker, WAL). Python'da yapılabilir. |
| Tek kurulum dosyası | Tauri + sidecar. Backend'in Rust'a taşınmasını beklemez. |
| Değiştirilebilir OCR motoru / GPU bağımsızlığı | Worker'ı ayrı bir process yapmak. Dilden bağımsız. |

Bu yüzden sıra şöyle: **ölç → Python'da düzelt → worker'ı ayır → Tauri ile paketle → Rust'a adım adım geç → donanım çeşitliliği.**
1–4. aşamalar tek başına çıkarılabilir bir ürün verir. 5. ve 6. aşamalar bekleyebilir.

---

## 1. Mevcut durum: repodan tespitler

### Geçişi kolaylaştıranlar
- `domain/interfaces` altındaki `IOCREngine`, `IDocumentRepository`, `IFileStorage`, `ITaskQueue`, `INotificationService` ve `ILogger` arayüzleri Rust `trait`'lerine birebir karşılık gelir.
- `Document`, `Page` ve `DocumentStatus` küçük, saf yapılar.
- Use case'lerin her biri tek bir iş yapıyor ve bağımlılıkları constructor ile alıyor.
- `engine/ocr.py` içindeki satır → layout bloğu eşleştirmesi saf geometri kodu ve Rust'a en kolay taşınacak parça. Gerçek 522 sayfalık golden testlerle korunuyor.

### Geçişi engelleyenler (Aşama 1'de düzeltilmeli)
| # | Sorun | Yer | Etkisi |
|---|---|---|---|
| E1 | Application katmanı `LocalFileStorage` import ediyor ve `isinstance` kontrolü yapıyor | `application/use_cases/process_page.py:7` | ✅ Düzeltildi (6. adım): `IFileStorage.get_page_image_path`; `application/` yalnızca `domain`'e bağımlı |
| E2 | Use case PDF'i kendisi resme çeviriyor (`from engine import preprocessor`) | `process_page.py` | ✅ Düzeltildi (6. adım): `IPageRasterizer` / `PdfiumRasterizer` |
| E3 | Use case `log_manager`'ı global olarak kullanıyor, `ILogger` enjekte edilmiyor | `process_page.py` | ✅ Düzeltildi (6. adım): `ILogger` use case'lere enjekte ediliyor |
| E4 | Surya modelleri import edilince yükleniyor | `engine/models.py:88` | FastAPI ile torch aynı process'te; worker ayrımının ana nedeni |
| E5 | Kuyruk tek GPU'da aynı anda 2 sayfa işliyor, batch yok | `async_processing_queue.py:19`, `engine/ocr.py` (`[pil_img]`) | GPU yetersiz besleniyor, VRAM çakışması |
| E6 | Sayfa başına `get_by_id` 3 kez çağrılıyor, her çağrı tüm sayfaları yüklüyor | `process_page.py` | Sayfa sayısıyla büyüyen DB yükü |
| E7 | SQLite WAL modu kapalı; her işlemde yeni bağlantı açılıyor | `database.py` | Eş zamanlı okuma/yazma yavaş |
| E8 | Kuyruk yalnızca bellekte | `async_processing_queue.py` | ✅ Düzeltildi (7. adım): açılışta `RecoverUnfinishedPagesUseCase` yarım kalan sayfaları yeniden kuyruğa alıyor |
| E9 | Confidence sabit `0.95` | `infrastructure/ocr/surya_ocr_engine.py:26` | ✅ Düzeltildi (8. adım): sayfa confidence'ı = satır ortalaması; `processing_time` da ölçülen süre |
| E10 | Frontend servis katmanını atlıyor; `localhost:8000` 5 dosyada doğrudan yazılmış | `FileList.tsx`, `useFileProcessing.ts`, `ImagePreview.tsx`, `LogContext.tsx`, `usePdfExport.ts` | ✅ Düzeltildi (Aşama 1 sırasında öne alındı): bileşenler yalnızca `services/` kullanıyor; adres yalnızca `api/client.ts`'te |
| E11 | ~~Hiç test yok~~ → Aşama 0'da kapatıldı | `backend/tests/` | — |
| E12 | `PRAGMA foreign_keys` kapalı; `ON DELETE CASCADE` çalışmıyor | `database.py` | Silinen dokümanların sayfa satırları DB'de kalıyor (xfail testi var) |
| E13 | `cancel_job` başka işlere ait sayfaları kuyruğa geri koyarken bitmemiş iş sayacını şişiriyor | `async_processing_queue.py` | ✅ Düzeltildi: alınan her öğe için `task_done`; sayaç tutarlı, `queue.join()` dönüyor |
| E14 | SQLite çağrıları async kod içinde senkron çalışıyor | Repository + use case'ler | Event loop bloklanıyor; 200 sayfada hız 459 → 318 sayfa/dk |
| E15 | `_group_lines_into_blocks` çıktısı kaydedilmeden atılıyor; frontend'deki `SectionView` hiçbir yerde kullanılmıyor | `surya_ocr_engine.py`, `SectionView.tsx` | ✅ Karar (9. adım): olduğu gibi kalıyor; kod silinmiyor, arayüz değişmiyor. Rust'a taşınmaz |
| E16 | PDFium thread-safe değil; iki worker aynı anda rasterize edince sayfalar "Data format error" ile düşüyor | `engine/preprocessor.py` | ✅ Düzeltildi (`0bf800e`): süreç genelinde `PDFIUM_LOCK` |

---

## 2. Hedef mimari

```
┌──────────────────────────────────────────────┐
│ apps/frontend  React 19 · TS · Tailwind      │  ← mevcut arayüz korunur
└───────────────▲──────────────────────────────┘
                │ Tauri IPC (invoke) + Channel/Event
┌───────────────┴──────────────────────────────┐
│ apps/desktop   Tauri 2 host                  │
│  crates/: domain · application · persistence │
│           storage · scheduler · pdf · layout │
│           ocr (gateway) · hardware · ipc     │
└───────────────▲──────────────────────────────┘
                │ JSON-RPC (stdio → named pipe), görüntü için shared memory
┌───────────────┴──────────────────────────────┐
│ workers/surya  Python + PyTorch (CUDA/ROCm/CPU)│
│ workers/onnx   ONNX Runtime + DirectML (ileride)│
└──────────────────────────────────────────────┘
```

Kurallar:
- Persistence **ayrı bir process değil**, ayrı bir crate (SQLx, parametrik SQL, ORM yok).
- Python yalnızca `workers/` altında kalır. Orkestrasyon, kuyruk, DB ve PDF işleri Rust'a geçer.
- Worker ile host arasındaki sözleşme `contracts/` altında versiyonlu JSON Schema olarak tutulur. Her iki taraf buna göre test edilir.
- Docker, Redis, RabbitMQ, Electron ve ayrı bir DB sunucusu kullanılmaz.

---

## 3. Aşamalar

### Aşama 0: Ölçüm ve güvenlik ağı — **büyük ölçüde tamamlandı (2026-12-13)**
**Amaç:** Sonraki her değişikliği sayıyla ölçebilmek ve davranışın korunduğunu kanıtlamak.

- [x] `benchmarks/make_sample_pdf.py`: telifsiz, deterministik 20 ve 200 sayfalık sentetik PDF'ler.
- [x] `benchmarks/run_benchmark.py`: üretim kod yolunu değiştirmeden aşama süreleri (rasterize / det_rec / layout / grouping / db.* / json_write / page_total), tepe RSS ve VRAM. `--no-ocr` modu GPU'suz makinede çalışır.
- [x] `backend/tests/` + pytest (`requirements-dev.txt`, Surya/torch gerektirmez):
  - Domain entity ve value object testleri.
  - Fake repo/kuyruk/OCR ile tüm use case testleri; SQLite repository ve kuyruk testleri.
  - Bulunan hatalar (E12, E13) `xfail(strict=True)` olarak kayıtlı; düzeltildiklerinde testler kendiliğinden kırmızıya döner ve xfail işareti kaldırılır.
- [x] Golden fixture'lar:
  - `tests/fixtures/layout_golden/`: elle hesaplanmış 7 sentetik vaka (repoda).
  - `tests/fixtures/layout_golden_local/`: `uploads/` klasöründeki 522 gerçek sayfadan yakalanan vakalar (kitap metni içerdiği için gitignore'da; `tests/tools/capture_layout_golden.py` ile yeniden üretilir).
  - `run_ocr` sonrası işleme, kayıtlı 522 sayfanın tamamını birebir yeniden üretiyor.
- [x] **Surya GPU baseline'ı (2026-12-15, `BASELINE.md` §2):** ısınmış 1 worker 3.4 sayfa/dk, 2 worker 3.8 sayfa/dk (fark yok, OCR seri); `det_rec` sayfa süresinin ~%85'i; tepe VRAM 7.6 GB.
- [x] **GPU ortamı (2026-12-15):** makineye AMD Radeon RX 9060 XT (16 GB, gfx1200) takıldı. `backend/venv-gpu` (Python 3.12) + AMD ROCm PyTorch 2.15.0+rocm10.2.0 (`backend/requirements-rocm.txt`). Kod değişmeden çalışıyor (`torch.cuda` ROCm'da da geçerli). İlk sayfa OCR'ı: model yükleme 6.6 s (ilk sefer indirme ile 156 s), ısınmış sayfa 14.5 s, tepe VRAM 7.6 GB. Bulunanlar: `surya-ocr` sabitlenmemişti ve 0.20+ API'si farklı → `==0.17.1` ve `transformers<5`; `make_sample_pdf.py` fontu Türkçe harfleri çizemiyor (hız ölçümünü etkilemez, doğruluk karşılaştırmasını etkiler).

**Bitti sayılır:** `pytest` geçiyor (1108 test + 2 xfail; 1044 tanesi yerel golden vaka); `benchmarks/BASELINE.md` dosyasında OCR'sız referans var, GPU referansı bekleniyor.

### Aşama 1: Python tarafında pipeline düzeltmeleri — **tamamlandı (2026-12-15)**
**Amaç:** Mimariyi değiştirmeden kazancın büyük kısmını almak ve E1–E16'yı kapatmak.

**Çalışma şekli:** Her adım ayrı uygulanır; testler ve (gerekiyorsa) önceki commit'le A/B benchmark
çalıştırılır, adım ayrı commit'lenir, sonuç kullanıcıya gösterilir ve **bir sonraki adım için onay alınır.**
Ölçümler `benchmarks/PROGRESS.md` dosyasına işlenir.

Tamamlananlar:
- [x] **1. E12** foreign keys açık (`11d6e38`); gerçek `restora.db`'deki 1505 yetim sayfa satırı yedek alınarak silindi (27.2 MB → 7.7 MB, yedek: `backend/restora.db.bak`).
- [x] **2. E7** WAL + `synchronous=NORMAL` (`0e2a47e`). Ölçülebilir hız farkı yok; eşzamanlı okuma/yazma için tutuldu.
- [x] **3. E6** hedefli sorgular: `get_summary`, `get_page`, `count_completed_pages` (`61d78b1`). 200 sayfa: 37.5 s → 26.3 s.
- [x] **E16** PDFium kilidi (`0bf800e`). Sayfa düşmeleri bitti; OCR'sız benchmark'ta rasterize seri olduğu için %30 maliyet (gerçek OCR'da önemsiz).
- [x] **4a. E14 (kısmi)** tek, uzun ömürlü, kilitli SQLite bağlantısı (`747c671`). DB sıcak yol 6.9 s → 0.3 s.
- [x] **5. E13** `cancel_job` alınan her öğe için `task_done` çağırıyor; bitmemiş iş sayacı tutarlı. Son `xfail` testi normal teste döndü (1129 test geçiyor).
- [x] **6. E1–E3** `IPageRasterizer` + `PdfiumRasterizer` (`PDFIUM_LOCK` taşındı), `IFileStorage.get_page_image_path`, `isinstance` kalktı, `ILogger` use case'lere enjekte ediliyor; `application/` yalnızca `domain`'e bağımlı (katman testi). Hız farkı yok (A/B).
- [x] **7. E8** Açılışta `RecoverUnfinishedPagesUseCase`: `PENDING`/`PROCESSING` sayfalar (`list_unfinished_pages`, tek sorgu) belge ve sayfa sırasıyla yeniden kuyruğa alınıyor; `PROCESSING` → `PENDING`; kaynak dosyası silinmişse sayfa `FAILED`. `init_db` artık kuyruktan önce çalışıyor. 1154 test geçiyor.
- [x] **8. E9** Sayfa confidence'ı satır confidence'larının ortalaması (`average_line_confidence`; satırsız sayfa 0.0). `processing_time` artık ölçülen süre (eskiden DB'de 0). Reprocess eski JSON'lardaki 0.95'e güvenmeyip satırlardan hesaplıyor. `scripts/backfill_page_metrics.py` gerçek DB'deki 522 sayfayı düzeltti (yedek: `backend/restora-before-e9.db.bak`): 487'si ≥ 0.95, 13'ü < 0.80, 12'si satırsız. 1164 test geçiyor.
- [x] **9. E15** Kullanıcı kararı: gruplama kodu ve `SectionView` olduğu gibi kalıyor (silinmiyor, arayüze bağlanmıyor). Kod değişikliği yok. Aşama 4'te `restora-layout` gruplamayı taşımaz.
- [x] `backend/restora.db` git takibinden çıkarıldı ve `.gitignore`'a eklendi (`62d2f49`); eski commit'lerde hâlâ duruyor.

Plandan çıkarılanlar (gerekçeli):
- ~~**4b.** Repository arayüzünü async yapmak~~ — 4a'dan sonra 200 sayfada toplam DB süresi 0.3 s (sayfa başına ~1.5 ms); event loop blokajı pratikte kalmadı. Async repository Aşama 4'te SQLx ile doğal olarak gelecek.
- ~~PDFium kilidini daraltmak (PNG yazmayı kilit dışına almak)~~ — maliyet yalnızca OCR'sız benchmark'ta görünüyor; gerçek kullanımda OCR sayfa başına saniyeler sürüyor ve zaten `_ocr_lock` ile seri.

Kalanlar (sırayla):
- [x] **10a.** ROCm verimli attention (`engine/gpu_env.py`): gerçek sayfada 16.9 → 7.0 s/sayfa (2.4×), VRAM 6.1 → 3.7 GB; 509 kelimede 1 fark (bkz. `PROGRESS.md`).
- [x] **10b. E5:** `GpuBatcher` GPU'ya tek kapı; batch `RESTORA_OCR_BATCH_SIZE`, varsayılan **1** (kullanıcı kararı). ROCm'da batch yeni belgelerde 2.4× yavaş (her yeni şekil ilk kez derleniyor); ısınmış kazanç yalnızca %17. CUDA'da / şekil yuvarlamayla Aşama 5'te yeniden ölçülecek (bkz. `PROGRESS.md`).

**Bitti sayılır:** Testler geçiyor; 20 sayfalık GPU benchmark'ında toplam süre ve en yüksek VRAM, baseline'la yan yana raporlanmış (200 sayfa yalnızca `--no-ocr`; kullanıcı kararı 2026-12-15: GPU testleri birkaç dakikayı geçmez). Hedef ≥ %30 hızlanma; tutmazsa nedeni yazılır.

### Aşama 2: OCR worker'ın ayrılması — **tamam**
**Amaç:** torch'u FastAPI'den çıkarmak ve OCR motorunu değiştirilebilir yapmak.

Alt adımlar (her biri ayrı commit; dosya taşıma worker süreciyle birlikte yapılır, geçici `sys.path` hilesi olmasın diye):
- [x] **2.1** Modeller import anında değil, `engine.models.load_models()` ile yüklenir (idempotent, `bool` döner). `engine` import'u torch/Surya/transformers yüklemiyor (testle korunuyor, GPU venv'inde de). FastAPI açılışta modelleri `asyncio.to_thread` ile kuyruktan önce yüklüyor; benchmark açıkça çağırıp süresini ölçüyor. `conftest.py`, golden yakalama aracı ve benchmark'taki `engine.models` stub'ları kalktı. 1190 test.
- [x] **2.2** `engine/` → `workers/surya/restora_surya/` (`gpu_env`, `batcher`, `models`, `ocr`; loglar stdlib `logging` ile stderr'e). `engine/core.py` ve `preprocessor.py` silindi: `ProcessPageUseCase` PDF'i zaten rasterize ediyor, OCR'a hep görüntü gidiyordu. `python -m restora_surya`: stdin/stdout JSON-RPC 2.0 (`capabilities`, `initialize`, `recognize_batch`, `health`, `shutdown`), istekler eşzamanlı, stdout yalnızca protokol. `contracts/ocr-worker.v1.json` (JSON Schema 2020-12); worker testleri her mesajı şemaya göre doğruluyor. Golden testler ve fixture'lar worker'a taşındı. GPU'da protokol üzerinden uçtan uca doğrulandı (initialize 8 s, gerçek sayfa 48 satır/9 blok, eksik dosya ayrı `error`). Kapanışta stdin okuyucu thread'i yüzünden CPython çöküyordu → `os._exit`. Geçici: backend `SuryaOCREngine` `restora_surya`'yı `sys.path` ile süreç içinde import ediyor; `backend/requirements.txt` worker'ınkini `-r` ile alıyor (2.3'te ikisi de kalkar). OCR logları bu arada arayüze değil stderr'e gidiyor. Testler: backend 118, worker 1096.
- [x] **2.3** Backend'de `WorkerOcrEngine` (`infrastructure/ocr/worker_ocr_engine.py`): açılışta `python -m restora_surya`'yı alt süreç olarak başlatıp `initialize` gönderir (`RESTORA_OCR_WORKER_PYTHON`, yoksa backend'in Python'u). Her sayfa ayrı `recognize_batch`; borular thread'lerle okunur (her event loop'ta çalışır). Worker çıkarsa bekleyen istekler düşer, sayfa yeni worker'da bir kez yeniden denenir; ikinci çökmede sayfa hata alır. Başlatma 5 dakikada en fazla 4 kez (bozuk kurulum sonsuz döngüye girmesin). Takılma: 30 s'de bir `health`, 60 s cevap yoksa öldürülür. İptal edilen sayfanın yanıtı gelince atılır (protokolde iptal yok, worker o sayfayı bitirir). Worker'ın log kayıtları UI log paneline, ilerleme çubukları ve traceback'ler backend'in stderr'ine. `SuryaOCREngine`, `sys.path` hilesi ve `requirements.txt`'teki `-r` kalktı; backend torch/Surya/`restora_surya` import etmiyor (testle korunuyor). Testler gerçek protokol döngüsünü (`serve()` sahte OCR alabiliyor) alt süreçte çalıştırır: çökme, ikinci çökme, başlatma sınırı, model yükleme hatası, iptal, takılma, kapanış, log aktarımı. Benchmark varsayılanı worker; aşama dökümü için `--in-process`. GPU'da: aynı 4 kitap sayfası worker'la 27.2 s, süreç içi 27.5 s (örnek PDF'te iki mod art arda 51–52 s, fark yok); sayfa okunurken worker öldürüldü → 8.5 s'de yeni worker, sayfa aynı sonuçla (48 satır, 9 blok) bitti; backend öldürülünce worker da kapanıyor. Testler: backend 130, worker 1096.
- [x] **2.4** `IOCREngine.capabilities()` → `OcrCapabilities` (motor, sürüm, `max_batch`, cihaz, diller; `pages_in_flight = 2 × max_batch`). Sözleşmeye `languages` eklendi: Surya 0.17 dil seçimi almıyor, her yazıyı okuyor → `null`. `WorkerOcrEngine` yetenekleri her worker başlangıcında `initialize`'dan sonra soruyor. Açılışta kuyruk genişliği buradan geliyor (`set_task_queue_width`; motor açılamazsa 2); backend artık `RESTORA_OCR_BATCH_SIZE` okumuyor, tek kaynak worker. Benchmark `--concurrency` varsayılanı da motorun bildirdiği. GPU'da: batch 1 → 2 sayfa, batch 2 → 4 sayfa; uygulama açılışı (`TestClient`) gerçek worker'la kuyruğu 4 genişlikte kurdu. Testler: backend 138, worker 1096.

Hedef maddeler:
- [x] `engine/` → `workers/surya/` (kendi `requirements.txt` dosyasıyla). Modeller import anında değil, `initialize` komutuyla yüklenir.
- [x] `contracts/ocr-worker.v1.json`: `capabilities`, `initialize`, `recognize_batch`, `shutdown`, `health` mesajları. Görüntü dosya yolu olarak gönderilir; shared memory Aşama 5'e kalır.
- [x] Taşıma katmanı: stdin/stdout üzerinden satır başına bir JSON-RPC mesajı. Bu basit, platformdan bağımsız ve hata ayıklaması kolay.
- [x] Backend'de `WorkerOcrEngine(IOCREngine)`: worker'ı başlatır, sağlık kontrolü yapar, çökünce yeniden başlatır, iptalde bekleyen istekleri düşürür.
- [x] `IOCREngine`'e `capabilities()` eklenir: desteklenen diller, batch limiti, cihaz bilgisi.

**Bitti sayılır:** Backend process'i torch yüklemeden açılıyor. Worker öldürülünce iş kaybolmadan yeniden başlıyor. Golden testler aynı çıktıyı veriyor.

### Aşama 3: Tauri kabuğu ve tek kurulum dosyası
**Amaç:** Kullanıcıya `RestoraSetup.exe` vermek. Backend henüz Python.

- [x] **E10** (öne alındı, `99fd5d6` + sonraki commit): ayrı bir `transport` modülü yerine mevcut katmanlar kullanıldı (kullanıcı kararı: "api ve services yeter"). `BASE_URL` yalnızca `api/client.ts`'te okunuyor (`toWebSocketUrl`, `toAssetUrl`); WebSocket'ler `RealtimeService`, resim adresleri `DocumentsQueryService.pageImageUrl`, iptal `OcrActionService.cancelDocument`. Kullanılmayan `LEGACY` adresleri ve `DocumentService` silindi. Tauri'de değişecek tek yer `api/client.ts`.
- [x] **3.1a** Monorepo düzeni: `frontend/` → `apps/frontend/` (yalnızca taşıma, kod değişikliği yok).
- [x] **3.1b** `apps/desktop/` (Tauri 2, `src-tauri`) iskeleti. Dev penceresi ve gömülü frontend'li debug exe, elle başlatılan backend ile denendi (belge listesi, sayfa görseli, WebSocket'ler). İkon hâlâ Tauri'nin varsayılanı; NSIS paketi henüz denenmedi.
- [x] **3.2** FastAPI backend PyInstaller ile `restora-api.exe` (klasör paketi, 55 MB) oldu; Tauri başlatıp durduruyor. Boş portu exe kendisi alıp hazır olunca stdout'a yazıyor, frontend adresi `backend_url` komutuyla alıyor; modeller yüklenirken hazırlık ekranı var. Pencere kapanınca ya da çökünce stdin kapanıyor, backend ve worker da kapanıyor (~1–2 s). İkinci açılış mevcut pencereyi öne getiriyor. Şimdilik worker `backend/venv-gpu`'dan, veri `backend/`'den geliyor (yollar derleme sırasında repodan alınır; worker 3.3'te exe oldu).
- [x] **3.3** Surya worker `surya-worker.exe` oldu (`workers/surya/surya-worker.spec`, 2.5 GB, yalnızca gfx1200; ölçümler `PROGRESS.md`). Backend onu Tauri'nin verdiği yoldan (`RESTORA_OCR_WORKER_EXE`) başlatıyor; çalışan uygulamada Python süreci kalmadı. Paket şimdilik `workers/surya/dist`'ten çalışıyor.
- [x] **3.4** OCR modelleri arka planda yükleniyor (kullanıcı isteği): API 1.6 s'de hazır (önceden 11–31 s), pencere hemen kullanılabiliyor. Model yüklenirken eklenen sayfalar kuyrukta bekliyor (`main.start_processing`), ilerleme ekranı bunu söylüyor; iptal bu sırada da çalışıyor.
- [x] **3.6** Worker paketi installer'a gömülmez; karta uygun paket ilk açılışta indirilir (`worker_package.py`, `workers/pack.py`): RX 9060 (XT) için ROCm 951 MB, diğer her makine için CPU 218 MB. **Kalan:** arşivleri herkese açık `restora-downloads` reposunun `ocr-worker-v1` release'ine yüklemek (`worker_packages.json`'daki adres); o zamana kadar kurulu uygulama OCR motorunu indiremez.
- [x] **3.5** (ilk gerçek sayfa 23.3 → 4.4 s, bkz. `PROGRESS.md`) Açılışta kısa bir GPU ısınma koşusu: ROCm yeni şekilleri ilk kez görünce derliyor; ısınmamış ilk belge ~%70 yavaş (bkz. `PROGRESS.md` 10b). 3.3'te görüldü: ilk sayfanın ~25 s'lik maliyeti her açılışta ödeniyor.
- [x] **3.7** (yarım kalan indirme kaldığı yerden sürüyor; `restora_surya/download.py`) Model ağırlıkları installer'a gömülmez. İlk açılışta ilerleme göstergesiyle `%LOCALAPPDATA%/Restora/models` klasörüne indirilir.
- [x] **3.7a** İlk açılışta onay (kullanıcı, 2026-12-29): eksik paket varsa ana ekran yerine kurulum sayfası açılır (boyut, disk alanı, donanım). Kullanıcı onaylamadan hiçbir şey indirilmez; ilerleme motor ve modeller için tek yüzdedir; hata nedeni ve "Tekrar dene" gösterilir (3.10 ile iki motorlu seçim ekranına dönüştü).
- [x] **3.8** Kurulu uygulamada veri klasörü (DB + uploads) `%APPDATA%/Restora`. Geliştirme (debug) derlemesi `backend/`'i kullanmaya devam eder. Eski `backend/restora.db` taşınmadı: içinde yalnızca test verisi var (kullanıcı, 2026-12-27) ve eski sürüm kimseye dağıtılmadı.
- [x] **3.9** NSIS installer (24 MB, Türkçe, yönetici izni istemez). Kurulum, güncelleme ve kaldırma denendi; kaldırınca motor ve modeller silinir, belgeler kalır (`nsis/hooks.nsh`).
- [x] **3.10** İki okuma motoru: Hassas (Surya) ve Hızlı (`workers/onnx`). İlk açılışta onay kutularıyla seçilir, seçilmeden bir şey indirilmez; yükleme öncesi pencerede sayfa seçiminin yanında hangisiyle okunacağı sorulur (tek motor varsa sorulmaz); ayarlardan sonradan kurulur ya da kaldırılır. Aynı anda yalnızca biri çalışır (`ocr_engines.py`). **Kalan:** `worker_packages.json`'daki üç arşivi `restora-downloads` release'ine yüklemek.
- [ ] CUDA paketi: denenecek NVIDIA kart yok; bu kartlar şimdilik CPU paketini alır.
- [ ] Uygulama ikonu hâlâ Tauri'nin varsayılanı; kurulum dosyası imzasız (SmartScreen uyarır). Python kurulu olmayan başka bir makinede denenmedi; testi hazır (`apps/desktop/sandbox/run.ps1`, Windows Sandbox), BIOS'ta sanallaştırma açılınca çalıştırılacak.

**Bitti sayılır:** Python veya Node kurulu olmayan temiz bir Windows makinede installer → açılış → PDF yükleme → OCR → PDF export akışı çalışıyor.

### Aşama 4: Rust çekirdeğine adım adım geçiş
**Amaç:** FastAPI'yi kaldırmak. Her adım çalışan bir ürün bırakır (strangler yaklaşımı).

Cargo workspace (`Cargo.toml` kökte), crate'ler şu sırayla:

| Sıra | Crate | Kaynak (bugün) | Not |
|---|---|---|---|
| 1 | `restora-domain` | `domain/` | Entity, VO, trait'ler; `serde` |
| 2 | `restora-persistence` | `infrastructure/database/`, `database.py` | SQLx + SQLite WAL, **mevcut şema korunur**, `sqlx migrate` |
| 3 | `restora-storage` | `infrastructure/storage/` | Dosya düzeni aynı kalır |
| 4 | `restora-ipc` + `restora-ocr` | `WorkerOcrEngine` | Aynı `contracts/` sözleşmesi; worker değişmez |
| 5 | `restora-scheduler` | `infrastructure/queue/` | Tokio; sınırlı kuyruk, batching, iptal (`CancellationToken`) |
| 6 | `restora-application` | `application/use_cases/` | Use case'ler birebir |
| 7 | `restora-layout` | `engine/ocr.py` → satır/blok eşleştirmesi (gruplama taşınmaz, bkz. E15 kararı) | Aşama 0'daki golden JSON'larla doğrulanır |
| 8 | `restora-pdf` | `engine/preprocessor.py` | `pdfium-render`; rasterize Rayon ile paralel |

Sunum katmanı geçişi:
- FastAPI router'ları → `#[tauri::command]`. Her use case taşındığında ilgili endpoint kapatılır.
- WebSocket → Tauri `Channel` (sayfa ilerlemesi) ve `emit` (loglar).
- `/uploads` statik servisi → `convertFileSrc` / asset protocol.
- Loglama → `tracing` + dosyaya yazan ve frontend'e event gönderen bir layer.
- Sidecar listesinden `restora-api.exe` çıkar; geriye yalnızca worker'lar kalır.

**Bitti sayılır:** Installer'da Python yalnızca `surya-worker.exe` içinde. Tüm golden testler ve benchmark'lar Rust tarafında geçiyor.

### Aşama 5: Donanım bağımsızlığı ve ileri optimizasyon
- [ ] `restora-hardware`: GPU üreticisi, VRAM ve sürücü tespiti (DXGI). Uygun runtime paketi seçilir ve indirilir.
- [ ] Runtime paketleri: `surya-cpu`, `surya-cuda`, `surya-rocm` (yalnızca desteklenen Radeon kartlar).
- [ ] VRAM'e göre otomatik batch boyutu; model sıcak tutulur, belirli süre boşta kalınca bellekten boşaltılır.
- [ ] Büyük görüntüler için shared memory (named file mapping); gereksiz PNG encode/decode kaldırılır.
- [ ] **Prototip (karar noktası):** Surya detection, recognition ve layout modellerinin ONNX'e çevrilmesi ve DirectML / Windows ML ile çalıştırılması. Doğruluk golden testlerle, hız benchmark'larla karşılaştırılır. Sonuca göre `workers/onnx` ürüne alınır ya da alınmaz.
- [ ] Frontend'de büyük belgeler için virtual scrolling.

### Aşama 6: Dağıtım olgunluğu
- [ ] Tauri updater ile imzalı otomatik güncelleme. Runtime ve modeller uygulamadan ayrı güncellenir.
- [ ] Kod imzalama sertifikası.
- [ ] Crash log ve teşhis paketi dışa aktarımı.

---

## 4. Riskler ve karar noktaları

| Risk | Etki | Önlem |
|---|---|---|
| ROCm'da batch, yeni belgelerde her şekil için derleme maliyeti ödüyor | Batch'ten beklenen hız alınamıyor | Batch varsayılan 1; Aşama 5'te şekil yuvarlama / ONNX ile yeniden ölçüm |
| PyInstaller + CUDA torch paketi birkaç GB | Kurulum ve güncelleme boyutu | Runtime'lar ayrı indirilir; CPU sürümü varsayılan |
| Surya modelleri ONNX'e sorunsuz çevrilemeyebilir | DirectML/WinML hedefi gecikir | Aşama 5'te prototip ve karar; PyTorch worker yedek olarak kalır |
| ROCm Windows desteği yalnızca belirli kartlarda | Bazı AMD kartlar CPU'ya düşer | Hardware tespiti + açık uyarı + ileride DirectML. RX 9060 XT (gfx1200) doğrulandı; geliştirme makinesi AMD olduğu için CUDA yolu yerelde test edilemiyor |
| Rust'a geçiş uzun sürer | Paralel iki backend bakımı | Strangler: her crate tek tek, golden testlerle; FastAPI kapandıkça silinir |
| Veri klasörünün taşınması | Mevcut kullanıcı verisi | Tek seferlik, geri alınabilir taşıma + yedek |
| Ajan kuralları Python'a özel (`.agents/rules/system.md`) | Rust kodunda tutarsızlık | Aşama 4 başında Rust/Tauri kural dosyası |

## 5. Hemen sonraki adım

1. Aşama 1 bitti; hız hedefi 10a ile karşılandı: gerçek sayfada 16.9 s → ~4.4 s/sayfa (ısınmış). Aşama 2 bitti (2.1–2.4); "bitti sayılır" ölçütlerinin üçü de karşılanıyor (backend torch yüklemiyor, worker öldürülünce iş kaybolmuyor, golden testler aynı). Sıradaki **Aşama 3** (Tauri kabuğu ve tek kurulum dosyası).
2. E10 öne alınarak bitirildi. Test sırasında bulunan takılma da düzeltildi: ilerleme akışı bağlanmadan biten işlerde ekran "0 / N"de kalıyordu; artık bağlantı açılınca belge durumu bir kez sorgulanıyor (`useFileProcessing.watchProgress`). Hatalı sayfa da artık belgeyi bitiriyor: tüm sayfalar bitince belge `COMPLETED`, en az biri hatalıysa `FAILED`; frontend sağlam sayfaları gösterip kullanıcıyı uyarıyor, belge listeden yeniden açılınca yalnızca hatalı/eksik sayfalar tekrar işleniyor.

Ortam notları: test/benchmark ortamı `backend/venv` (Python 3.15, `requirements-dev.txt`; Surya/torch yok). Testler iki yerden: `backend/` ve `workers/surya/` içinde `..\venv\Scripts\python.exe -m pytest` (worker için `..\..\backend\venv\...`).
GPU ortamı `backend/venv-gpu` (Python 3.12, ROCm; kurulum `requirements-rocm.txt` başında). Testler iki ortamda da geçiyor.
Testler: `backend\venv\Scripts\python.exe -m pytest` (backend/ içinden). Benchmark örnekleri:
`benchmarks/make_sample_pdf.py --pages 20|200`. A/B için önceki commit scratchpad'de `git worktree` ile açılıp
iki taraf art arda 3'er kez çalıştırılır.
