"""GPU runtime settings that must be in place before the first model call.

On AMD (ROCm) PyTorch keeps the memory-efficient attention kernels
(AOTriton) behind an "experimental" switch and falls back to the slow
math path. Surya's encoder spends most of its time in attention, so the
switch matters: on an RX 9060 XT real book pages went from 16.9 s to
7.0 s per page and peak VRAM from 6.1 GB to 3.7 GB, with the same text
on 508 of 509 words (see benchmarks/PROGRESS.md).

CUDA and CPU builds ignore the variable.
"""

import os

ROCM_EFFICIENT_ATTENTION = "TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL"


def configure_gpu_env(environ=os.environ) -> None:
    """Turn on ROCm efficient attention unless the user has set it already.

    PyTorch reads the variable once, at the first attention call, so this
    must run before any model is used.
    """
    environ.setdefault(ROCM_EFFICIENT_ATTENTION, "1")
