"""Peak memory, measured rather than estimated.

Two different quantities are available and they are not interchangeable. Peak
CUDA allocation is what the ball detector's cost is about: REPRO-RESULTS.md
reports 1402 MiB for one triplet at batch size 1, and that is a GPU number. Peak
host resident set is what a CPU-only job costs. Recording whichever one happened
to be available into a single column would produce a number nobody can compare,
so the caller gets both the value and which one it is, and `jobs.peak_mem_source`
stores the second.

No new dependency. torch is already required for the engines, and host RSS comes
from the platform: GetProcessMemoryInfo on Windows, getrusage elsewhere.
"""

from __future__ import annotations

import sys
from typing import Optional

CUDA_ALLOCATED = "cuda_allocated"
HOST_RSS = "host_rss"


def reset_peak() -> None:
    """Start a fresh measurement window. Call before the work, not after."""
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.reset_peak_memory_stats()
    except ImportError:
        pass


def _cuda_peak_mb() -> Optional[float]:
    try:
        import torch

        if not torch.cuda.is_available():
            return None
        peak = torch.cuda.max_memory_allocated()
        # Zero means CUDA was initialised but the job never allocated on it, so
        # this is a CPU job and the GPU number would be a misleading zero.
        return peak / 1024**2 if peak > 0 else None
    except ImportError:
        return None


def _host_peak_rss_mb() -> Optional[float]:
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            counters = PROCESS_MEMORY_COUNTERS()
            counters.cb = ctypes.sizeof(counters)
            ok = ctypes.WinDLL("psapi").GetProcessMemoryInfo(
                ctypes.WinDLL("kernel32").GetCurrentProcess(),
                ctypes.byref(counters),
                counters.cb,
            )
            if not ok:
                return None
            return counters.PeakWorkingSetSize / 1024**2
        except Exception:
            return None

    try:
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # Linux reports kilobytes, macOS reports bytes.
        divisor = 1024 if sys.platform.startswith("linux") else 1024**2
        return peak / divisor
    except Exception:
        return None


def peak_memory() -> tuple[Optional[float], Optional[str]]:
    """Return (megabytes, source), or (None, None) if neither is measurable.

    CUDA wins when the job actually allocated on the GPU, because that is the
    constraint that decides whether the pipeline runs on the target hardware.
    """
    cuda = _cuda_peak_mb()
    if cuda is not None:
        return cuda, CUDA_ALLOCATED
    host = _host_peak_rss_mb()
    if host is not None:
        return host, HOST_RSS
    return None, None
