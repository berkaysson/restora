# Restora Desktop

Tauri 2 shell that shows `apps/frontend` in a native window and runs the
backend (`restora-api.exe`) for as long as the window is open.

- `src-tauri/src/backend.rs` starts the exe. The exe takes a free port and
  prints it once it serves requests; the frontend waits for that through the
  `backend_url` command and shows a startup screen meanwhile. The OCR models
  load in the background after that; pages uploaded earlier wait for them.
- Closing the window closes the exe's stdin, which makes it shut down along
  with the OCR worker. This also happens if the app crashes.

Where files are:

| | Installed app | Debug build |
|---|---|---|
| Documents (`restora.db`, `uploads`) | `%APPDATA%/Restora` | `backend/` |
| OCR workers | downloaded to `%LOCALAPPDATA%/Restora/worker/<engine>` | `workers/surya/dist/surya-worker`; `workers/onnx/dist/onnx-worker` if it exists |
| OCR models | downloaded to `%LOCALAPPDATA%/Restora/models/<engine>` | the workers' own caches |

There are two engines: `accurate` (Surya) and `fast` (ONNX Runtime). On the first
start the app asks which to download; nothing is downloaded before that. The
gear button installs and removes them later (`infrastructure/ocr/ocr_engines.py`).
`backend/infrastructure/ocr/worker_packages.json` lists the packages. For Surya
the app picks ROCm for a Radeon RX 9060 (XT), else CPU, where it is slow; the
fast engine is then the recommended one. A broken download continues where it stopped, also after a
restart. Uninstalling removes the worker and models; documents only if
"delete application data" is ticked (`src-tauri/nsis/hooks.nsh`).

Do not run `python main.py` next to a debug build: both use the same database.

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
npm run build                              # installer: src-tauri/target/release/bundle/nsis/
```

## Testing the installer

`sandbox/run.ps1` installs the built setup in Windows Sandbox, a clean Windows
that is thrown away afterwards: install, first start and its download, OCR of a page, restart,
uninstall (documents stay), reinstall, uninstall with documents. This
computer's own Restora is not touched.

```powershell
powershell -ExecutionPolicy Bypass -File sandbox\run.ps1
```

Needs Windows Pro, virtualization turned on in the BIOS (AMD: SVM Mode, Intel:
VT-x), the `Containers-DisposableClientVM` Windows feature, a built installer
and every listed archive in `workers/dist/packages`. Surya's models are copied from
this computer; `-DownloadModels` downloads them (3 GB) as a user would. Results,
logs and a screenshot go to `sandbox/results/`. After a failure the sandbox
stays open.

It installs both engines and reads a page with each. It has no graphics card, so
it tests the CPU packages only. Not covered: ROCm,
PDF export and the installer's own windows (it installs silently).

`sandbox/test-install.ps1 -ApiOnly -Api <restora-api.exe> -Work <folder>
-Packages <folder> -Models <folder> -Results <folder>` runs the steps between
install and uninstall without a sandbox, with all files in `-Work`.

## Releasing

1. `npm run build:worker`, and the CPU worker (see `workers/surya/README.md`),
   if the worker changed; then `workers/pack.py` for each.
2. Upload the archives listed in `worker_packages.json` from
   `workers/dist/packages` to the release in its `url`. It is in the
   public repository `restora-downloads`, as this one is private. Installed apps
   cannot start OCR before that. Copy the changed worker source there too:
   the accurate engine's archives contain Surya (GPL), so their source must be
   available.
   Keep the older archives there: older app versions ask for them.
3. `npm run build:api`, then `npm run build`.
4. `sandbox/run.ps1` (see above).

To try an installed app before the upload, serve `workers/dist/packages` over HTTP and
set `RESTORA_OCR_PACKAGE_URL` to that address.
