# Restora Desktop

Tauri 2 shell that shows `apps/frontend` in a native window.

The backend is not bundled yet: start it first (`python main.py` in `backend/`),
the window talks to `http://localhost:8000`.

## Requirements

- [Rust](https://rustup.rs) (stable, MSVC) and the Visual Studio C++ build tools
- Node.js, with `npm install` run in both `apps/frontend` and `apps/desktop`

## Commands

```bash
npm run dev                                # window + Vite dev server with hot reload
npm run build -- --debug --no-bundle       # exe with the frontend embedded, no installer
```
