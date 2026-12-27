# Restora Desktop

Tauri 2 shell that shows `apps/frontend` in a native window and runs the
backend (`restora-api.exe`) for as long as the window is open.

- `src-tauri/src/backend.rs` starts the exe. The exe takes a free port and
  prints it once the OCR models are loaded; the frontend waits for that through
  the `backend_url` command and shows a startup screen meanwhile.
- Closing the window closes the exe's stdin, which makes it shut down along
  with the OCR worker. This also happens if the app crashes.

Not packaged yet: the OCR worker runs from `backend/venv-gpu`, and documents
are kept in `backend/`. The app therefore only works on the machine it was
built on. Do not run `python main.py` at the same time: both use the same
database.

## Requirements

- [Rust](https://rustup.rs) (stable, MSVC) and the Visual Studio C++ build tools
- Node.js, with `npm install` run in both `apps/frontend` and `apps/desktop`
- `backend/venv` with `requirements-dev.txt`, and `backend/venv-gpu`
  (see `backend/requirements-rocm.txt`)

## Commands

```bash
npm run build:api                          # backend/dist/restora-api; first, and after every backend change
npm run dev                                # window + Vite dev server with hot reload
npm run build -- --debug --no-bundle       # exe with the frontend embedded, no installer
```
