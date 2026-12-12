"""Time each pipeline step and free GPU memory around it (6 GB card: one model at a time).

torch is only touched if a model already imported it, so cache hits stay fast.
"""

from __future__ import annotations

import gc
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass


@dataclass
class StepTiming:
    name: str
    seconds: float = 0.0
    peak_mb: float = 0.0
    cached: bool = False


def _torch():  # type: ignore[no-untyped-def]
    return sys.modules.get("torch")


def free_gpu() -> None:
    gc.collect()
    torch = _torch()
    if torch is not None and torch.cuda.is_available():
        torch.cuda.synchronize()
        torch.cuda.empty_cache()


def resolve_device(device: str = "auto") -> str:
    if device != "auto":
        return device
    import torch

    return "cuda" if torch.cuda.is_available() else "cpu"


@contextmanager
def gpu_step(name: str, timings: list[StepTiming] | None = None) -> Iterator[StepTiming]:
    timing = StepTiming(name)
    torch = _torch()
    if torch is not None and torch.cuda.is_available():
        free_gpu()
        torch.cuda.reset_peak_memory_stats()
    t0 = time.perf_counter()
    try:
        yield timing
    finally:
        torch = _torch()  # the step may have imported it
        if torch is not None and torch.cuda.is_available():
            torch.cuda.synchronize()
            timing.peak_mb = torch.cuda.max_memory_allocated() / 2**20
        timing.seconds = time.perf_counter() - t0
        free_gpu()
        if timings is not None:
            timings.append(timing)
