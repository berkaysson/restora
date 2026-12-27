# PyInstaller: `pyinstaller --noconfirm restora-api.spec` → dist/restora-api/
# One folder, not one file: a single file unpacks itself on every start.

a = Analysis(
    ["restora_api.py"],
    datas=[("infrastructure/ocr/worker_packages.json", "infrastructure/ocr")],
    excludes=["tkinter"],
)
pyz = PYZ(a.pure)
# console=True keeps stdin/stdout, which the desktop shell talks through; the
# shell starts it without a console window.
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="restora-api", console=True, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="restora-api", upx=False)
