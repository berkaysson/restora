# Restora

Restora digitizes scanned book pages on your own computer: it reads the text
with [Surya OCR](https://github.com/datalab-to/surya), lets you check and
correct it next to the page image, and exports it as a PDF. Documents never
leave the machine.

## Features

- **OCR** of PDFs and images, with layout analysis (headings, footnotes, tables...)
- **Editor** with the text at its place on the page; words the OCR was unsure
  about are highlighted, and page parts can be hidden for one page or all
- **PDF export**, searchable, in the original layout or as flowing text, for all pages or a range
- **English and Turkish** interface; English unless you choose otherwise
- **Page selection** before upload: all pages or only some, such as `1-5,7,10-*`
- **Long documents** are processed page by page in the background; unfinished
  pages continue after a restart
- Runs on an AMD Radeon RX 9060 (XT) or, much more slowly, on the CPU; a
  development setup can use any GPU that PyTorch supports

## Installing (Windows)

`npm run build` in [`apps/desktop`](apps/desktop/README.md) makes the installer. On first start the app
asks which OCR engine to download: accurate (3.2 to 3.9 GB) or fast (0.2 GB), or both; after
that it works offline.

## Structure

| Folder | |
|---|---|
| [`apps/desktop`](apps/desktop/README.md) | Desktop app (Tauri): window, installer, starts the backend |
| [`apps/frontend`](apps/frontend/README.md) | User interface (React, TypeScript, Vite, daisyUI) |
| [`backend`](backend/README.md) | API, page queue and SQLite database (Python, FastAPI) |
| [`workers/surya`](workers/surya/README.md) | The accurate OCR engine in its own process (Surya, PyTorch) |
| [`workers/onnx`](workers/onnx/README.md) | The fast OCR engine (PP-OCR, ONNX Runtime) |
| `contracts` | The protocol between the backend and the OCR worker |
| [`benchmarks`](benchmarks/README.md) | Speed measurements and their history |

## Development

Needs Python 3.12 or later and Node.js. For a GPU, set up the OCR environment
first: `backend/requirements-rocm.txt` (AMD) or the PyTorch wheel for your card.

```powershell
cd backend
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
$env:RESTORA_OCR_WORKER_PYTHON = "$PWD\venv-gpu\Scripts\python.exe"
venv\Scripts\python.exe main.py
```

`RESTORA_OCR_WORKER_PYTHON` is the Python with Surya and torch
(`workers/surya/requirements.txt`). In a second terminal:

```powershell
cd apps/frontend
npm install
npm run dev
```

The app is then at `http://localhost:5173`, the API's documentation at
`http://localhost:8000/docs`.

Tests, which need neither a GPU nor the models:

```powershell
cd backend; venv\Scripts\python.exe -m pytest
cd workers\surya; ..\..\backend\venv\Scripts\python.exe -m pytest
```
