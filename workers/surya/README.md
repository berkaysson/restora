# Restora Surya OCR worker

Runs Surya OCR (detection, recognition, layout) in its own process, so the
host (today the FastAPI backend, later the Rust core) never loads torch.
It speaks JSON-RPC 2.0 over stdin/stdout, one JSON object per line, as
specified in [`contracts/ocr-worker.v1.json`](../../contracts/ocr-worker.v1.json).

The backend starts it itself (`backend/infrastructure/ocr/worker_ocr_engine.py`):
on startup it launches the worker and sends `initialize`, sends each page as a
`recognize_batch`, restarts the worker if it exits or stops answering `health`
(retrying the page once), and forwards its log records to the UI log panel.
The interpreter is `RESTORA_OCR_WORKER_PYTHON`, or the backend's own if unset;
it needs this folder's requirements and torch. If `RESTORA_OCR_WORKER_EXE` is
set, the backend runs that packaged worker instead; the desktop app does.

## Layout

| File | Role |
|---|---|
| `restora_surya/__main__.py` | Entry point: `python -m restora_surya`. Keeps stdout for the protocol; everything else goes to stderr. |
| `restora_surya/server.py` | JSON-RPC methods: `capabilities`, `initialize`, `recognize_batch`, `health`, `shutdown`. |
| `restora_surya/models.py` | Loads the Surya predictors once, on `initialize` (never on import). |
| `restora_surya/download.py` | Downloads the models with progress; a broken download continues. |
| `restora_surya/ocr.py` | `run_ocr(image_path)`: Surya inference and the post-processing (line → layout label fusion, block grouping). |
| `restora_surya/batcher.py` | `GpuBatcher`: the only path to the GPU, one batch at a time. |
| `restora_surya/gpu_env.py` | Turns on ROCm efficient attention before the first model call. |

## Running

Install torch for your GPU first (AMD/ROCm: see `backend/requirements-rocm.txt`),
then `pip install -r requirements.txt`. To talk to it by hand, from this folder:

```powershell
..\..\backend\venv-gpu\Scripts\python.exe -m restora_surya
```

A session:

```json
{"jsonrpc": "2.0", "id": 1, "method": "initialize"}
{"jsonrpc": "2.0", "id": 2, "method": "recognize_batch", "params": {"images": ["C:/.../page_001.png"]}}
{"jsonrpc": "2.0", "id": 3, "method": "shutdown"}
```

Requests may overlap; answers come back by `id`. Closing stdin also stops the
worker. Settings: `RESTORA_OCR_BATCH_SIZE` (default 1, see
`benchmarks/PROGRESS.md` step 10b) and `TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL`
(set to 1 unless you set it).

## Packaging

With the Python whose torch should be in the package, from this folder:

```powershell
..\..\backend\venv-gpu\Scripts\python.exe -m pip install -r requirements-build.txt
..\..\backend\venv-gpu\Scripts\python.exe -m PyInstaller --noconfirm surya-worker.spec
```

This writes `dist/surya-worker/` (2.5 GB with ROCm for gfx1200). It needs no
Python, but only suits that GPU family. Model weights are not included.

The CPU package comes from its own environment, `backend/venv-cpu` (Python
3.12, `pip install torch torchvision -r requirements.txt -r requirements-build.txt`):

```powershell
..\..\backend\venv-cpu\Scripts\python.exe -m PyInstaller --noconfirm --distpath dist/cpu --workpath build/cpu surya-worker.spec
```

The desktop app downloads these packages. `workers/pack.py` archives them
into `workers/dist/packages/` and lists them in the backend's `worker_packages.json`:

```powershell
..\..\backend\venv\Scripts\python.exe ..\pack.py surya-rocm-gfx1200 dist/surya-worker
..\..\backend\venv\Scripts\python.exe ..\pack.py surya-cpu dist/cpu/surya-worker
```

## Tests

Tests need no torch or GPU (models are never loaded):

```powershell
..\..\backend\venv\Scripts\python.exe -m pytest
```

They cover the server against the contract, a real child-process session,
the batcher, and the golden layout cases in `tests/fixtures/`. The 522 local
cases in `layout_golden_local/` hold book text and stay out of git; rebuild
them with `tests/tools/capture_layout_golden.py`.
