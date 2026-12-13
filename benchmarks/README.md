# Benchmarks

Restora OCR pipeline'ının aşama bazlı performans ölçümü. Referans sonuçlar
[BASELINE.md](BASELINE.md) dosyasındadır; ham çıktılar `results/` altına yazılır (gitignore).

## Kurulum

```powershell
cd backend
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements-dev.txt
# Gerçek OCR ölçümü için ayrıca (GPU'lu makinede, uygun torch sürümüyle):
venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Örnek belgeler

Telifsiz, deterministik, taranmış kitap sayfasına benzeyen PDF'ler üretir (`samples/`, gitignore):

```powershell
backend\venv\Scripts\python.exe benchmarks\make_sample_pdf.py --pages 20
backend\venv\Scripts\python.exe benchmarks\make_sample_pdf.py --pages 200
```

Gerçek bir kitap taraması da girdi olarak verilebilir (`--pages N` ile ilk N sayfa).

## Çalıştırma

```powershell
# OCR olmadan: rasterize + DB + dosya yükü (Surya/torch gerekmez)
backend\venv\Scripts\python.exe benchmarks\run_benchmark.py benchmarks\samples\sample_20.pdf --no-ocr

# Gerçek Surya OCR ile
backend\venv\Scripts\python.exe benchmarks\run_benchmark.py benchmarks\samples\sample_20.pdf --label gpu-c2
backend\venv\Scripts\python.exe benchmarks\run_benchmark.py benchmarks\samples\sample_20.pdf --concurrency 1 --label gpu-c1
```

Script üretimdeki kod yolunu değiştirmeden çalıştırır
(`UploadDocumentUseCase → AsyncProcessingQueue → ProcessPageUseCase → SuryaOCREngine`);
geçici bir DB ve klasör kullanır, gerçek `restora.db` ve `uploads/` klasörüne dokunmaz.

| Aşama | Ölçülen şey |
|---|---|
| `rasterize` | PDF sayfasını PNG'ye çevirme (scale=3) |
| `ocr_total` | `SuryaOCREngine.process_page` |
| `det_rec` | Surya detection + recognition |
| `layout` | Surya layout analizi |
| `grouping` | `_group_lines_into_blocks` |
| `db.*` | Repository çağrıları (yöntem bazında) |
| `json_write` | `page_XXX_ocr.json` yazımı |
| `page_total` | Bir sayfanın uçtan uca süresi |

`--no-ocr` modunda OCR yerine, mevcut 522 gerçek sayfanın ortalamasında
(30 satır, 8 blok, ~12 KB) sabit bir sonuç kullanılır; böylece DB maliyeti gerçekçi ölçülür.
