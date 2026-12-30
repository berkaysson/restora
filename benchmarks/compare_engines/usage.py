"""Memory of the current process on Windows, read the same way for every engine."""

import os
import subprocess


def process_usage() -> dict:
    """Peak RAM and the dedicated VRAM held right now, in GB."""
    script = (
        f"(Get-Process -Id {os.getpid()}).PeakWorkingSet64;"
        f"((Get-Counter '\\GPU Process Memory(pid_{os.getpid()}_*)\\Dedicated Usage' -ErrorAction SilentlyContinue)"
        ".CounterSamples | Measure-Object CookedValue -Sum).Sum"
    )
    output = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True).stdout.split()
    values = [round(float(v.replace(",", ".")) / 1e9, 2) for v in output]
    return {"peak_ram_gb": values[0] if values else None, "vram_gb": values[1] if len(values) > 1 else None}
