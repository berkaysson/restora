# Restora 2.0 Geçiş Planı (Güncel)

> Durum: **Aşama 0 büyük ölçüde tamamlandı (GPU baseline bekleniyor)** · Tarih: 2026-12-13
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
| E1 | Application katmanı `LocalFileStorage` import ediyor ve `isinstance` kontrolü yapıyor | `application/use_cases/process_page.py:7` | Bağımlılık kuralı ihlali; temiz crate ayrımını engeller |
| E2 | Use case PDF'i kendisi resme çeviriyor (`from engine import preprocessor`) | `process_page.py` | Rasterize işi bir arayüzün arkasında değil |
| E3 | Use case `log_manager`'ı global olarak kullanıyor, `ILogger` enjekte edilmiyor | `process_page.py` | Test edilemez, taşınamaz |
| E4 | Surya modelleri import edilince yükleniyor | `engine/models.py:88` | FastAPI ile torch aynı process'te; worker ayrımının ana nedeni |
| E5 | Kuyruk tek GPU'da aynı anda 2 sayfa işliyor, batch yok | `async_processing_queue.py:19`, `engine/ocr.py` (`[pil_img]`) | GPU yetersiz besleniyor, VRAM çakışması |
| E6 | Sayfa başına `get_by_id` 3 kez çağrılıyor, her çağrı tüm sayfaları yüklüyor | `process_page.py` | Sayfa sayısıyla büyüyen DB yükü |
| E7 | SQLite WAL modu kapalı; her işlemde yeni bağlantı açılıyor | `database.py` | Eş zamanlı okuma/yazma yavaş |
| E8 | Kuyruk yalnızca bellekte | `async_processing_queue.py` | Uygulama kapanınca bekleyen işler kayboluyor |
| E9 | Confidence sabit `0.95` | `infrastructure/ocr/surya_ocr_engine.py:26` | Düşük confidence filtreleri yanlış veriyle çalışıyor |
| E10 | Frontend servis katmanını atlıyor; `localhost:8000` 4 dosyada doğrudan yazılmış | `FileList.tsx`, `useFileProcessing.ts`, `ImagePreview.tsx`, `LogContext.tsx` | Tauri'ye geçişte her biri ayrıca değiştirilmek zorunda |
| E11 | ~~Hiç test yok~~ → Aşama 0'da kapatıldı | `backend/tests/` | — |
| E12 | `PRAGMA foreign_keys` kapalı; `ON DELETE CASCADE` çalışmıyor | `database.py` | Silinen dokümanların sayfa satırları DB'de kalıyor (xfail testi var) |
| E13 | `cancel_job` başka işlere ait sayfaları kuyruğa geri koyarken bitmemiş iş sayacını şişiriyor | `async_processing_queue.py` | `queue.join()` hiç dönmüyor; güvenli kapanış/drain yapılamıyor (xfail testi var) |
| E14 | SQLite çağrıları async kod içinde senkron çalışıyor | Repository + use case'ler | Event loop bloklanıyor; 200 sayfada hız 459 → 318 sayfa/dk |
| E15 | `_group_lines_into_blocks` çıktısı kaydedilmeden atılıyor; frontend'deki `SectionView` hiçbir yerde kullanılmıyor | `surya_ocr_engine.py`, `SectionView.tsx` | Ölü hesaplama; Rust'a taşınmasına gerek yok |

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
- [ ] **Açık:** Surya ile GPU baseline'ı. Bu makinede Surya/torch/NVIDIA yok; GPU'lu makinede `BASELINE.md` §2 komutları çalıştırılmalı.

**Bitti sayılır:** `pytest` geçiyor (1108 test + 2 xfail; 1044 tanesi yerel golden vaka); `benchmarks/BASELINE.md` dosyasında OCR'sız referans var, GPU referansı bekleniyor.

### Aşama 1: Python tarafında pipeline düzeltmeleri
**Amaç:** Mimariyi değiştirmeden kazancın büyük kısmını almak ve E1–E9'u kapatmak.

- [ ] **E1/E2:** `IPageRasterizer` arayüzü (domain) ve `PdfiumRasterizer` implementasyonu (infrastructure). `IFileStorage`'a `get_page_image_path` eklenir, `isinstance` kontrolü kalkar.
- [ ] **E3:** `ILogger` use case'lere enjekte edilir.
- [ ] **E5:** Tek GPU worker. Kuyruktan N sayfa alınır ve Surya predictor'larına liste halinde verilir (`[img1, …, imgN]`). Batch boyutu ayarlanabilir; VRAM'e göre otomatik ayarlama sonra gelir. Rasterize ve post-process CPU'da GPU ile eş zamanlı çalışır.
- [ ] **E6:** Repository'ye `get_page(job_id, page_number)`, `get_status(job_id)` ve `count_completed(job_id)` eklenir. Sayfa başına en fazla 3 küçük sorgu yapılır.
- [ ] **E7:** `PRAGMA journal_mode=WAL`, `synchronous=NORMAL`, tek uzun ömürlü bağlantı.
- [ ] **E8:** Açılışta `PENDING`/`PROCESSING` durumundaki sayfalar yeniden kuyruğa alınır. Bu kuyruğu dayanıklı hale getirir; ayrı bir tablo gerekmez.
- [ ] **E9:** Surya satır confidence değerleri okunur; sayfa confidence'ı bunların ortalaması olur.
- [ ] **E12:** Her bağlantıda `PRAGMA foreign_keys=ON`; mevcut DB'deki yetim sayfa satırları temizlenir.
- [ ] **E13:** `cancel_job` sayacı tutarlı tutar (geri konan her öğe için `task_done`) ya da iptal, kuyruğu boşaltmak yerine yalnızca bayrağa dayanır.
- [ ] **E14:** DB çağrıları `asyncio.to_thread` ile ya da tek bir DB thread'i üzerinden çalışır; event loop bloklanmaz.
- [ ] **E15:** Gruplanmış blokların akıbetine karar verilir: ya kullanılır (kaydedilir ve `SectionView` bağlanır) ya da `_group_lines_into_blocks` ve `SectionView` kaldırılır.

**Bitti sayılır:** Testler geçiyor; 20 ve 200 sayfalık benchmark'ta toplam süre ve en yüksek VRAM, baseline'la yan yana raporlanmış. Hedef ≥ %30 hızlanma; tutmazsa nedeni yazılır.

### Aşama 2: OCR worker'ın ayrılması
**Amaç:** torch'u FastAPI'den çıkarmak ve OCR motorunu değiştirilebilir yapmak.

- [ ] `engine/` → `workers/surya/` (kendi `requirements.txt` dosyasıyla). Modeller import anında değil, `initialize` komutuyla yüklenir.
- [ ] `contracts/ocr-worker.v1.json`: `capabilities`, `initialize`, `recognize_batch`, `shutdown`, `health` mesajları. Görüntü dosya yolu olarak gönderilir; shared memory Aşama 5'e kalır.
- [ ] Taşıma katmanı: stdin/stdout üzerinden satır başına bir JSON-RPC mesajı. Bu basit, platformdan bağımsız ve hata ayıklaması kolay.
- [ ] Backend'de `WorkerOcrEngine(IOCREngine)`: worker'ı başlatır, sağlık kontrolü yapar, çökünce yeniden başlatır, iptalde bekleyen istekleri düşürür.
- [ ] `IOCREngine`'e `capabilities()` eklenir: desteklenen diller, batch limiti, cihaz bilgisi.

**Bitti sayılır:** Backend process'i torch yüklemeden açılıyor. Worker öldürülünce iş kaybolmadan yeniden başlıyor. Golden testler aynı çıktıyı veriyor.

### Aşama 3: Tauri kabuğu ve tek kurulum dosyası
**Amaç:** Kullanıcıya `RestoraSetup.exe` vermek. Backend henüz Python.

- [ ] **E10:** Frontend'deki tüm HTTP/WS çağrıları `services/` ve tek bir `transport` modülüne toplanır. `BASE_URL` yalnızca orada okunur.
- [ ] Monorepo düzeni: `frontend/` → `apps/frontend/`; `apps/desktop/` (Tauri 2, `src-tauri`).
- [ ] FastAPI backend PyInstaller ile `restora-api.exe` olur ve Tauri **sidecar** olarak çalışır. Port dinamik seçilir, frontend'e Tauri komutuyla iletilir.
- [ ] Surya worker ayrı bir sidecar olur (`surya-worker.exe`). Backend onu Tauri'nin verdiği yoldan başlatır.
- [ ] Model ağırlıkları installer'a gömülmez. İlk açılışta ilerleme göstergesiyle `%LOCALAPPDATA%/Restora/models` klasörüne indirilir.
- [ ] Veri klasörü (DB + uploads) `%APPDATA%/Restora` altına taşınır; eski `backend/restora.db` için tek seferlik taşıma yapılır.
- [ ] NSIS installer; CPU runtime varsayılan, CUDA runtime ayrıca indirilir.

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
| 7 | `restora-layout` | `engine/ocr.py` → satır/blok eşleştirmesi (ve E15 kararına göre gruplama) | Aşama 0'daki golden JSON'larla doğrulanır |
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
| PyInstaller + CUDA torch paketi birkaç GB | Kurulum ve güncelleme boyutu | Runtime'lar ayrı indirilir; CPU sürümü varsayılan |
| Surya modelleri ONNX'e sorunsuz çevrilemeyebilir | DirectML/WinML hedefi gecikir | Aşama 5'te prototip ve karar; PyTorch worker yedek olarak kalır |
| ROCm Windows desteği yalnızca belirli kartlarda | Bazı AMD kartlar CPU'ya düşer | Hardware tespiti + açık uyarı + ileride DirectML |
| Rust'a geçiş uzun sürer | Paralel iki backend bakımı | Strangler: her crate tek tek, golden testlerle; FastAPI kapandıkça silinir |
| Veri klasörünün taşınması | Mevcut kullanıcı verisi | Tek seferlik, geri alınabilir taşıma + yedek |
| Ajan kuralları Python'a özel (`.agents/rules/system.md`) | Rust kodunda tutarsızlık | Aşama 4 başında Rust/Tauri kural dosyası |

## 5. Hemen sonraki adım

1. GPU'lu makinede Surya baseline'ı alınır (`benchmarks/BASELINE.md` §2).
2. Aşama 1 başlar. Önerilen sıra (riski düşük ve ölçülebilir olandan başlayarak): E12 → E7 → E6 + E14 (OCR'sız benchmark'ta hemen görünür) → E13 → E1–E3 → E5 (GPU baseline'ı gerektirir) → E8 → E9 → E15 kararı.
