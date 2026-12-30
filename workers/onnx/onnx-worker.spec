# PyInstaller: `pyinstaller --noconfirm onnx-worker.spec` → dist/onnx-worker/
# One package for every machine: DirectML finds the graphics card at run time.

a = Analysis(
    ["onnx_worker.py"],
    pathex=[".", "../surya"],  # the protocol loop is the Surya worker's
    hiddenimports=["restora_onnx.engine"],
    excludes=["tkinter", "torch", "surya", "sympy", "matplotlib", "pytest"],
)
# OpenCV brings FFmpeg for video files (~30 MB); pages are images.
a.binaries = [b for b in a.binaries if "opencv_videoio_ffmpeg" not in b[0]]
pyz = PYZ(a.pure)
# console=True keeps stdin/stdout, which carry the protocol; the backend starts
# it without a console window.
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="onnx-worker", console=True, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="onnx-worker", upx=False)
