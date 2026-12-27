# Restora Desktop

Tauri 2 shell that shows `apps/frontend` in a native window and runs the
backend (`restora-api.exe`) for as long as the window is open.

- `src-tauri/src/backend.rs` starts the exe. The exe takes a free port and
  prints it once it serves requests; the frontend waits for that through the
  `backend_url` command and shows a startup screen meanwhile. The OCR models
  load in the background after that; pages uploaded earlier wait for them.
- Closing the window closes the exe's stdin, which makes it shut down along
  with the OCR worker. This also happens if the app crashes.

The OCR worker (`surya-worker.exe`, 2.5 GB) is not copied into the app: it runs
from `workers/surya/dist`, and documents are kept in `backend/`. The app
therefore only works on the machine it was built on. Do not run `python main.py` at the same time: both use the same
database.

## Requirements

- [Rust](https://rustup.rs) (stable, MSVC) and the Visual Studio C++ build tools
- Node.js, with `npm install` run in both `apps/frontend` and `apps/desktop`
- `backend/venv` with `requirements-dev.txt`
- `backend/venv-gpu` (see `backend/requirements-rocm.txt`) with
  `workers/surya/requirements-build.txt`, to build the worker

## Commands

```bash
npm run build:api                          # backend/dist/restora-api; first, and after every backend change
npm run build:worker                       # workers/surya/dist/surya-worker; first, and after every worker change (~4 min)
npm run dev                                # window + Vite dev server with hot reload
npm run build -- --debug --no-bundle       # exe with the frontend embedded, no installer
```
