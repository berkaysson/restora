# PyInstaller: `pyinstaller --noconfirm surya-worker.spec` → dist/surya-worker/
# Run it with the Python that has torch: the package contains that torch build,
# so it only suits the GPU family it was installed for.

import os
from importlib.util import find_spec

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

site = os.path.dirname(os.path.dirname(find_spec("torch").origin))

# Compilers and headers of the ROCm SDK (2.1 GB). OCR never starts them: kernels
# for new page shapes are compiled in-process, by amd_comgr.dll.
SKIPPED_FOLDERS = {
    os.path.join("_rocm_sdk_core", *parts)
    for parts in (("lib", "llvm"), ("include",), ("share",), ("libexec",))
}
SKIPPED_FILES = (".lib", ".exe", ".py", ".pyc", ".h", ".hpp", ".cmake", ".pdb")


def files_below(folder):
    """(source, target folder) of every runtime file below site-packages/folder."""
    found = []
    for current, folders, files in os.walk(os.path.join(site, folder)):
        relative = os.path.relpath(current, site)
        folders[:] = [f for f in folders if os.path.join(relative, f) not in SKIPPED_FOLDERS]
        found += [
            (os.path.join(current, f), relative)
            for f in files
            if not f.lower().endswith(SKIPPED_FILES)
        ]
    return found


datas = collect_data_files("surya")
hiddenimports = collect_submodules("surya")
for distribution in ("torch", "transformers", "surya-ocr"):
    datas += copy_metadata(distribution)

if find_spec("_rocm_sdk_core"):
    # torch finds these by path and by package metadata, which PyInstaller cannot see.
    for folder in (
        "_rocm_sdk_core",
        "_rocm_sdk_libraries",
        os.path.join("torch", "lib", "aotriton.images"),
        os.path.join("torch", ".kpack"),
    ):
        datas += files_below(folder)
    datas += copy_metadata("rocm", recursive=True)
    hiddenimports += ["_rocm_sdk_core", "_rocm_sdk_libraries"]
    hiddenimports += collect_submodules("rocm_sdk") + collect_submodules("rocm_bootstrap")

# torchvision loads its native operators by path; without them Surya fails to import.
torchvision = os.path.join(site, "torchvision")
binaries = [
    (os.path.join(torchvision, f), "torchvision")
    for f in os.listdir(torchvision)
    if f.endswith((".pyd", ".dll"))
]

# torch_cpu.dll needs this part of the Visual C++ runtime. PyInstaller takes it for
# a part of Windows and leaves it out, but a clean Windows does not have it.
binaries.append(
    (os.path.join(os.environ["SystemRoot"], "System32", "vcruntime140_threads.dll"), ".")
)

a = Analysis(
    ["surya_worker.py"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "torchaudio", "openai", "streamlit", "matplotlib", "pytest"],
)
pyz = PYZ(a.pure)
# console=True keeps stdin/stdout, which carry the protocol; the backend starts
# it without a console window.
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="surya-worker", console=True, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="surya-worker", upx=False)
