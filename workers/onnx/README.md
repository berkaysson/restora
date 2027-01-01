# Restora fast OCR worker

PaddleOCR models on ONNX Runtime: small, quick, and one package for every
DirectX 12 graphics card (AMD, NVIDIA, Intel) or none. It speaks the same
protocol as the Surya worker ([`contracts/ocr-worker.v1.json`](../../contracts/ocr-worker.v1.json))
and uses its protocol loop, batcher and download code from `workers/surya`.

Surya reads Turkish more accurately, above all on poor scans. Measurements:
[`benchmarks/compare_engines`](../../benchmarks/compare_engines/README.md).

| Step | Model (Apache 2.0, PaddlePaddle on Hugging Face) | Size |
|---|---|---:|
| Find lines | `PP-OCRv6_small_det` | 10 MB |
| Read lines | `latin_PP-OCRv5_mobile_rec`, limited to Turkish and English letters | 8 MB |
| Layout, reading order | `PP-DocLayoutV3` | 131 MB |

`initialize` downloads them (fixed revisions, checked by SHA-256) into
`ppocr` below `MODEL_CACHE_DIR`, or `~/.cache/restora`.

## Running and tests

With Python 3.12, from this folder:

```powershell
py -3.12 -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
venv\Scripts\python.exe -m pytest
venv\Scripts\python.exe -m restora_onnx
```

`RESTORA_ONNX_DEVICE=cpu` keeps it off the graphics card. When the card cannot
be used the worker reads on the processor by itself.

## Packaging

```powershell
venv\Scripts\python.exe -m pip install -r requirements-build.txt
venv\Scripts\python.exe -m PyInstaller --noconfirm onnx-worker.spec
```

`dist/onnx-worker/` is 216 MB. The desktop app downloads it as a 73 MB archive,
made and listed in the backend's `worker_packages.json` by:

```powershell
..\..\backend\venv\Scripts\python.exe ..\pack.py onnx dist/onnx-worker
```
