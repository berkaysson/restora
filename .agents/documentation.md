# Restora Backend: Clean Architecture & DDD Dokümantasyonu

Bu doküman, Restora projesinin Clean Architecture (Temiz Mimari) ve Domain-Driven Design (DDD) prensiplerine göre yapılandırılmış backend mimarisini, katmanlarını, bileşenlerini ve veri akış modellerini detaylandırmak amacıyla hazırlanmış teknik başvuru kılavuzudur.

---

## 1. Mimari Prensipler ve Tasarım

Restora backend sistemi, **Clean Architecture** ve **Domain-Driven Design (DDD)** felsefesini esas alır. Bu mimarinin temel amacı; iş mantığını (business logic) veritabanlarından, web çerçevelerinden (FastAPI), harici OCR kütüphanelerinden (Surya) ve diğer tüm altyapı detaylarından tamamen bağımsız ve soyut tutmaktır.

### Ana Kurallar:

1.  **Bağımlılık Yönü (Dependency Rule):** Bağımlılıklar her zaman içeriye doğru akar. Domain katmanı en içeridedir ve dışındaki hiçbir katmandan (Application, Infrastructure, API) haberdar değildir.
2.  **Arayüzlerle Ayrıştırma (Port & Adapter):** Domain katmanı, ihtiyaç duyduğu servisleri soyut arayüzler (Interfaces / Ports) olarak tanımlar. Bu arayüzlerin somut implementasyonları (Adapters) ise Infrastructure katmanında yer alır.
3.  **Tek Sorumluluk İlkesi (Single Responsibility):** Her use case (kullanım senaryosu) yalnızca tek bir iş akışını orkestre etmekten sorumludur.

---

## 2. Detaylı Dosya ve Klasör Yapısı

Sistemin güncel dosya dağılımı aşağıdaki gibidir:

```text
backend/
├── domain/                         # Çekirdek İş Mantığı (Core Domain)
│   ├── entities/                   # Durum ve İş Mantığı Barındıran Sınıflar
│   │   ├── document.py             # Document Aggregate Root
│   │   └── page.py                 # Page Entity nesnesi
│   ├── value_objects/              # Değişmez Kavramlar ve Tipler
│   │   ├── document_status.py      # Durum Enum Tanımları (PENDING, PROCESSING, vb.)
│   │   ├── document_edits.py       # Kullanıcının düzenlemeleri (OCR sonucundan ayrı)
│   │   ├── external_log.py         # Dışarıdan gelen log kaydı
│   │   ├── ocr_capabilities.py     # OCR motorunun batch limiti, cihazı, dilleri
│   │   ├── ocr_engine_choice.py    # Seçilebilen motorlar ve kurulum durumları
│   │   ├── ocr_engine_status.py    # OCR motorunun anlık durumu
│   │   └── ocr_result.py           # OCRResult ve LayoutData yapıları
│   ├── exceptions/                 # Hata Tipleri
│   │   └── business_exceptions.py  # İş kuralları ihlallerinde fırlatılan hatalar
│   └── interfaces/                 # Portlar (Soyut Arayüzler)
│       └── __init__.py             # IDocumentRepository, IFileStorage, IOCREngine vb.
│
├── application/                    # Uygulama Mantığı (Use Cases)
│   ├── use_cases/                  # İş Akışlarının Orkestrasyonu
│   │   ├── upload_document.py      # Doküman yükleme ve başlatma akışı
│   │   ├── process_page.py         # Tek sayfanın OCR süreçlerini yürütme
│   │   ├── reprocess_document.py   # Mevcut dokümanın eksik sayfalarını yeniden işleme
│   │   ├── get_document.py         # Tek bir dokümanın detayını sorgulama
│   │   ├── get_document_edits.py   # Kaydedilmiş düzenlemeleri getirme
│   │   ├── save_document_edits.py  # Düzenlemeleri kaydetme
│   │   ├── list_documents.py       # Dokümanları listeleme
│   │   ├── delete_document.py      # Doküman silme (dosyalar ve DB dahil)
│   │   ├── cancel_document.py      # Süren işlemi iptal edip dokümanı silme
│   │   ├── recover_unfinished_pages.py # Yarım kalan sayfaları açılışta kuyruğa alma
│   │   ├── get_ocr_engine_status.py # OCR motorunun durumunu sorgulama
│   │   ├── manage_ocr_engines.py   # Motorları listeleme, kurma ve kaldırma
│   │   └── ingest_external_log.py  # Dışarıdan gelen logu yayınlama
│   └── dto/                        # Data Transfer Objects (Veri Taşıma Şablonları)
│       ├── document_dto.py         # Document, Page, OCRResult Pydantic şemaları
│       ├── edits_dto.py            # Düzenlemelerin şeması
│       ├── engine_dto.py           # OCR motoru durumu şeması
│       └── log_dto.py              # Dış log isteği şeması
│
├── infrastructure/                 # Dış Teknoloji Adaptörleri (Adapters)
│   ├── database/                   # Veritabanı Erişim Katmanı
│   │   ├── sqlite_document_repository.py # IDocumentRepository SQLite implementasyonu
│   │   └── mappers.py              # DB satırları ve Domain Entity'leri arasında dönüşüm
│   ├── storage/                    # Dosya Depolama Sistemi
│   │   └── local_file_storage.py   # IFileStorage Yerel Dosya Sistemi implementasyonu
│   ├── ocr/                        # OCR Motoru Adaptörü
│   │   ├── ocr_engines.py          # IOCREngines; iki motor arasında seçim, kurma, kaldırma
│   │   ├── ocr_engine_setup.py     # Motorların klasörlerini ve worker'larını tanımlama
│   │   ├── worker_ocr_engine.py    # IOCREngine; tek bir motorun worker sürecini yönetir
│   │   ├── worker_package.py       # Karta uygun worker paketini seçip indirme
│   │   └── worker_packages.json    # İndirilebilir worker paketlerinin listesi
│   ├── pdf/                        # PDF Adaptörü
│   │   └── pdfium_rasterizer.py    # IPageRasterizer pypdfium2 implementasyonu
│   ├── queue/                      # Görev Kuyruğu (Task Queue)
│   │   └── async_processing_queue.py # ITaskQueue asenkron worker kuyruğu
│   ├── notifications/              # Bildirim ve Yayın Adaptörü
│   │   └── websocket_notification_service.py # INotificationService WebSocket implementasyonu
│   ├── logging/                    # Log Adaptörü
│   │   └── websocket_logger.py     # ILogger implementasyonu (LogManager'a iletir)
│   └── exceptions.py               # Altyapı seviyesindeki hatalar
│
├── api/                            # Sunum Katmanı (Presentation)
│   ├── routers/                    # FastAPI Yönlendiricileri
│   │   ├── ocr.py                  # Yükleme, silme, iptal ve yeniden işleme API'leri
│   │   ├── documents.py            # Sorgulama API'leri
│   │   ├── websocket.py            # Sayfa ilerleme durumunu bildiren WS uç noktası
│   │   ├── engines.py              # Motorları listeleme, kurma ve kaldırma API'leri
│   │   ├── engine_status.py        # OCR motorunun durumunu yayınlayan WS uç noktası
│   │   ├── logs.py                 # Canlı sistem loglarını yayınlayan WS uç noktası
│   │   └── logs_api.py             # Dışarıdan log kabul eden HTTP uç noktası
│   ├── dependencies.py             # Dependency Injection (DI) Fabrika Fonksiyonları
│   └── router.py                   # Tüm API yönlendiricilerinin birleştirildiği yer
│
├── database.py                     # SQLite tablo şemaları ve bağlantı yönetimi
├── logger.py                       # Sistem geneli log yöneticisi (LogManager)
├── main.py                         # FastAPI uygulamasının başlatılması ve olay yönetimi
├── server.py                       # uvicorn ile çalıştırma (geliştirme ve masaüstü modu)
└── restora_api.py                  # Masaüstü uygulamasının başlattığı restora-api.exe girişi
```

OCR modelleri backend sürecinde çalışmaz. İki motor vardır: "Hassas" (Surya, `workers/surya/`) ve "Hızlı" (ONNX, `workers/onnx/`). Her biri ayrı bir süreçtir; iki taraf arasındaki mesajlar `contracts/ocr-worker.v1.json` ile tanımlıdır.

---

## 3. Katmanların Detaylı İncelenmesi

### 3.1. Domain Katmanı (domain/)

Dış dünyaya ait hiçbir bağımlılığı yoktur. Sadece saf Python dil özelliklerini kullanır.

- **Document Entity (domain/entities/document.py):**
  Sistemin ana agregasyon köküdür (Aggregate Root). Bir dokümanın kimliğini, yüklenen orijinal dosya adını, toplam sayfa sayısını, işlenen sayfa sayısını, genel durumunu ve o dokümana ait tüm `Page` nesnelerini içinde barındırır.
- **Page Entity (domain/entities/page.py):**
  Tek bir sayfanın bilgilerini, durumunu, oluşturulan sayfa görseli yolunu, hata mesajını ve sayfanın OCR sonuçlarını (`ocr_result`, `layout_data`) tutar.
- **Interfaces (domain/interfaces/\_\_init\_\_.py):**
  - `IDocumentRepository`: Veritabanı okuma, yazma, güncelleme ve silme işlevlerini tanımlar.
  - `IFileStorage`: Fiziksel PDF dosyalarının, dönüştürülen sayfa görsellerinin ve çıkartılan JSON çıktılarının depolanmasını soyutlar.
  - `IPageRasterizer`: PDF'in sayfa sayısını okumayı ve sayfalarını görsele dönüştürmeyi soyutlar.
  - `IOCREngine`: Tek bir sayfa görseli üzerinde OCR ve mizanpaj analizi yapılmasını, motorun yeteneklerini (`capabilities`) ve anlık durumunu (`status`) soyutlar.
  - `IOCREngines`: Kullanıcının seçebildiği motorları listelemeyi, kurmayı ve kaldırmayı soyutlar; her sayfayı belgenin motoruyla okur.
  - `ITaskQueue`: Dokümanın sayfalarını arka planda asenkron işlemek üzere kuyruğa ekleme ve iptal etme işlemlerini tanımlar.
  - `INotificationService`: İşlem süreçlerindeki anlık güncellemeleri istemcilere bildirmek için kullanılır.
  - `ILogger`: Log mesajlarının istemcilere iletilmesini soyutlar.

### 3.2. Application Katmanı (application/)

Uygulama kullanım senaryolarını barındırır. İş akışlarını orkestre etmek için sadece Domain entity'lerini ve soyut Port arayüzlerini kullanır.

- **UploadDocumentUseCase:**
  1.  Dosya adı ve içeriğini (bytes) alır.
  2.  Benzersiz bir `job_id` (UUID) üretir.
  3.  `IFileStorage` ile dosyayı kaydeder.
  4.  `IPageRasterizer.count_pages` ile PDF'in sayfa sayısını okur (resimler tek sayfadır).
  5.  Bir `Document` entity'si oluşturup, altındaki sayfaları `PENDING` durumuyla hazırlar ve `IDocumentRepository.save` ile veritabanına kaydeder.
  6.  Her bir sayfayı işlenmek üzere `ITaskQueue` kuyruğuna gönderir.
- **ProcessPageUseCase:**
  Arka planda çalışan kuyruk worker'ı tarafından tetiklenir.
  1.  Sayfa durumunu `PROCESSING` yapar ve `INotificationService` ile UI'a bildirir.
  2.  İşlenen dosya bir PDF ise ilgili sayfayı `IPageRasterizer` ile PNG'ye dönüştürür; resim dosyasını doğrudan kullanır.
  3.  `IOCREngine.process_page` metodunu çağırarak metinleri ve sayfa koordinatlarını (layout) çıkarır.
  4.  Doküman bu sırada silindiyse ya da iptal edildiyse sonucu kaydetmeden çıkar.
  5.  Elde edilen JSON çıktısını `IFileStorage` kullanarak kaydeder.
  6.  Sayfa durumunu `COMPLETED` olarak günceller ve veri tabanına kaydeder. Hata olursa sayfa `FAILED` olur.
  7.  Dokümanın ilerlemesini hesaplar ve yayınlar. Tüm sayfalar bittiğinde doküman `COMPLETED`, en az bir sayfa hatalıysa `FAILED` olur.
- **ReprocessDocumentUseCase:**
  Mevcut bir dokümanı yeniden işler. Diskte OCR JSON'u bulunan sayfaları OCR çalıştırmadan bu dosyadan geri yükler; yalnızca JSON'u olmayan ya da okunamayan sayfaları `PENDING` yapıp kuyruğa ekler.
- **CancelDocumentUseCase:**
  Dokümanın kuyruktaki ve çalışan sayfalarını iptal eder, dosyalarını ve veritabanı kaydını siler, istemcilere `job_cancelled` olayını yayınlar.
- **RecoverUnfinishedPagesUseCase:**
  Uygulama açılırken çalışır. Önceki oturumda yarım kalan (`PENDING` / `PROCESSING`) sayfaları yeniden kuyruğa ekler; kaynak dosyası silinmiş sayfaları `FAILED` yapar.
- **GetDocumentEditsUseCase / SaveDocumentEditsUseCase:**
  Kullanıcının düzelttiği ve sildiği satırları, gizlediği etiketleri `document_edits` tablosunda belge başına tek kayıt olarak okur ve yazar. Satırlar orijinal OCR satırlarının sıra numarasıyla tutulur; OCR sonucu değişmez.
- **Diğerleri:**
  `GetDocumentUseCase`, `ListDocumentsUseCase` ve `DeleteDocumentUseCase` sorgulama ve silme işlemlerini, `GetOcrEngineStatusUseCase` motor durumunu, `IngestExternalLogUseCase` dışarıdan gelen logları yürütür.

### 3.3. Infrastructure Katmanı (infrastructure/)

Domain ve Application katmanlarında tanımlanan tüm soyut arayüzlerin somut implementasyonlarını içerir.

- **SqliteDocumentRepository:**
  `IDocumentRepository` arayüzünü SQLite üzerinden implemente eder. SQL sorgularını yönetir. Sayfa güncellemelerinde N+1 sorgu problemini engellemek için `save_page` ve `update_document_progress` gibi optimize edilmiş atomik metotlar barındırır.
- **DatabaseMapper:**
  Veritabanından dönen ham satır yapılarını (`sqlite3.Row`) Domain katmanındaki `Document` ve `Page` sınıflarına dönüştürür. Böylece veri tabanı şemasındaki değişiklikler sadece mapper seviyesinde izole edilir.
- **LocalFileStorage:**
  Sisteme yüklenen tüm dosyaları `uploads/{job_id}/` yapısında organize eder. Sayfa görsellerini ve OCR JSON sonuçlarını yerel disk üzerinde saklar.
- **OcrEngines:**
  İki motoru yönetir; aynı anda yalnızca biri çalışır. Kurulu masaüstü uygulamasında motorları kullanıcı seçer: kurulum paketi ve modelleri indirir, kaldırma ikisini de siler. Her belge hangi motorla okunacağını saklar (`documents.engine`).
- **WorkerOcrEngine:**
  Modeli kendisi çalıştırmaz; ayrı bir alt süreç olan worker'ı (`workers/surya` veya `workers/onnx`) başlatır ve onunla stdin/stdout üzerinden JSON-RPC 2.0 konuşur. Bu sayede backend torch, Surya veya ONNX Runtime yüklemez.
  - Her sayfayı ayrı bir `recognize_batch` isteğiyle gönderir, yanıtı `OCRResult` ve `LayoutData` nesnelerine dönüştürür.
  - Worker çökerse sayfayı yeni bir worker'da bir kez daha dener; ikinci çökmede sayfa hata alır. `health` isteğine yanıt vermeyen worker'ı kapatır.
  - Surya worker'ını `RESTORA_OCR_WORKER_EXE` ile verilen exe'den, o yoksa `python -m restora_surya` ile başlatır (Python yolu: `RESTORA_OCR_WORKER_PYTHON`). Kurulu masaüstü uygulamasında ekran kartına uygun paketi önce `WorkerInstaller` indirir.
- **PdfiumRasterizer:**
  `IPageRasterizer` arayüzünü pypdfium2 ile implemente eder. PDFium thread-safe olmadığı için tüm çağrılar tek bir kilit (`PDFIUM_LOCK`) altında yapılır.
- **AsyncProcessingQueue:**
  `ITaskQueue` arayüzünün `asyncio.Queue` tabanlı implementasyonudur. Sayfaları hemen kabul eder, ancak OCR modelleri yüklendikten sonra işlemeye başlar (`main.start_processing`). Aynı anda işlenen sayfa sayısı motorun bildirdiği batch limitinden gelir. Kuyruktan aldığı her sayfayı `ProcessPageUseCase` ile işler.
- **WebSocketNotificationService:**
  Olayları `api/routers/websocket.py` içindeki bağlantı yöneticisi üzerinden yayınlar. İstemciler `/api/v2/ws/progress/{job_id}` adresine bağlanarak dokümanın sayfa sayfa işlenme ilerlemesini anlık JSON formatında alırlar.
- **WebSocketLogger:**
  `ILogger` arayüzünü implemente eder; mesajları `logger.py` içindeki `LogManager`'a iletir.

### 3.4. API (Presentation) Katmanı (api/)

Web isteklerini alan, doğrulayan ve ilgili Use Case'i tetikleyen FastAPI katmanıdır.

- **Dependency Injection (api/dependencies.py):**
  `get_repository()`, `get_storage()`, `get_task_queue()` gibi fabrika fonksiyonları aracılığıyla somut sınıfların (adapters) singleton örneklerini oluşturur ve Use Case sınıflarına enjekte eder. FastAPI endpoint'leri sadece `Depends(get_upload_use_case)` gibi DI çağrıları yapar.
- **Yönlendiriciler (routers/):**
  - `ocr.py`: Yükleme, listeleme, silme, iptal ve yeniden işleme API uç noktaları.
  - `documents.py`: Belgeleri ve bunlara ait sayfaları sorgulayan API uç noktaları ve düzenlemeler (`GET` / `PUT /api/v2/documents/{job_id}/edits`).
  - `websocket.py`: İlerleme durumu yayını yapan WebSocket sunucusu.
  - `logs.py`: Sistem genelinde `logger.py` tarafından üretilen logları anlık olarak tarayıcıya yayınlayan WebSocket sunucusu.
  - `logs_api.py`: Dışarıdan gelen logları kabul eden HTTP uç noktası (`POST /api/v2/logs`).
  - `engines.py`: Motorları listeleyen, kuran ve kaldıran API uç noktaları (`/api/v2/engines`).
  - `engine_status.py`: OCR motorunun durumunu (indiriliyor, başlıyor, hazır, durdu) ve CPU/GPU bilgisini yayınlayan WebSocket sunucusu (`/api/v2/ws/engine`).

---

## 4. Sistem Çalışma Akışları (Veri Akışı)

### 4.1. Yeni Belge Yükleme ve İşleme Akışı

```text
[Kullanıcı / Tarayıcı]
       │
       │ 1. POST /api/v2/ocr/upload (Multipart File)
       ▼
┌────────────────────────────────────────────────────────┐
│ FastAPI Router (api/routers/ocr.py)                    │
│  └─ Enjekte edilen: UploadDocumentUseCase              │
└───────────────────┬────────────────────────────────────┘
                    │
                    │ 2. execute(filename, file_bytes)
                    ▼
┌────────────────────────────────────────────────────────┐
│ UploadDocumentUseCase                                  │
│  ├─ 3. IFileStorage.save_file() -> Diske Kayıt         │
│  ├─ 4. PDF sayfa sayısını oku                         │
│  ├─ 5. Document & Page domain varlıklarını yarat       │
│  ├─ 6. IDocumentRepository.save() -> DB'ye kaydet      │
│  └─ 7. ITaskQueue.enqueue_page() -> Sayfaları sıraya at│
└───────────────────┬────────────────────────────────────┘
                    │
                    │ 8. Arka Planda Asenkron Tetikleme
                    ▼
┌────────────────────────────────────────────────────────┐
│ Görev İşleyici Worker (AsyncProcessingQueue)           │
│  └─ Tetiklenen: ProcessPageUseCase                     │
└───────────────────┬────────────────────────────────────┘
                    │
                    │ 9. execute(job_id, page_number, file_path)
                    ▼
┌────────────────────────────────────────────────────────┐
│ ProcessPageUseCase                                     │
│  ├─ 10. Sayfa durumunu 'PROCESSING' yap & WS'den yay   │
│  ├─ 11. IPageRasterizer -> PDF sayfasını PNG'ye çevir  │
│  ├─ 12. IOCREngine.process_page() -> OCR worker'ı      │
│  ├─ 13. Çıktı JSON dosyasını diske yaz                 │
│  ├─ 14. Sayfayı ve Doküman ilerlemesini DB'de güncelle │
│  └─ 15. İlerleme durumunu WS üzerinden yayınla         │
└────────────────────────────────────────────────────────┘
```

---

## 5. Mimarinin Sağladığı Avantajlar

Uygulanan bu yeni Clean Architecture ve DDD mimarisi projeye şu somut yararları sağlamıştır:

> [!TIP]
> **Esneklik:** İleride SQLite yerine PostgreSQL veya MongoDB gibi farklı bir veritabanına geçilmek istendiğinde, sadece `SqliteDocumentRepository` yerine yeni bir adaptör yazılması yeterlidir. Domain ve Application katmanlarındaki tek bir satır kod bile değişmez.

> [!NOTE]
> **Test Edilebilirlik:** İş mantığı (Use Case'ler) harici hiçbir veritabanı veya OCR kütüphanesine doğrudan bağlı olmadığından, sahte nesneler (Mock/Fake Repository, Mock Storage) kullanılarak saniyeler içerisinde birim testlere (Unit Tests) tabi tutulabilir.

> [!IMPORTANT]
> **Paralel ve Güvenli İşleme:** Çoklu sayfa işlemeleri asenkron bir worker kuyruğuna (`AsyncProcessingQueue`) devredildiği için API istekleri sayfaların işlenmesini beklemeden yanıtlanır (doküman bilgisi döner) ve sunucu kilitlenmeden sayfalar arka planda sırayla işlenir. Bu esnada WebSocket üzerinden sayfa bazında ilerleme takibi yapılabilir.
