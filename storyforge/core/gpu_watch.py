"""One guard for every Blender the film tools start (D-088).

macOS writes a `*.gpuRestart` report each time the GPU resets. Counting them only before a start let the three resets of 2026-12-26 happen
under a render already running, 80 seconds from first to last. The reports are now also watched WHILE rendering: the first new one kills Blender.
"""

from __future__ import annotations

import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

GPU_RESET_DIR = Path("/Library/Logs/DiagnosticReports")
WORKERS = 1       # two are a third faster and stay within 4 GB of VRAM, yet a long queue at two reset the GPU
REST_S = 4.0      # between batches, so that the desktop gets the GPU too


STOPPED = "the GPU was reset while rendering: Blender was stopped to protect the machine; do not retry, report it"


class GpuReset(RuntimeError):
    pass


def reports() -> set[Path]:
    return set(GPU_RESET_DIR.glob("*.gpuRestart")) if GPU_RESET_DIR.is_dir() else set()


def blender_count(wanted: int = WORKERS, minutes: float = 15.0) -> int:
    """How many Blender processes may run now. Starting new ones on a GPU that keeps resetting takes the whole desktop down (2026-12-25: 19 resets
    in 9 minutes, then a forced power-off), so one recent reset means one process at a time and two mean stop."""
    resets = sum(time.time() - p.stat().st_mtime < minutes * 60 for p in reports())
    if resets >= 2:
        raise GpuReset(f"the GPU was reset {resets} times in the last {minutes:.0f} minutes: rendering stopped to protect the machine; do not retry, report it")
    return 1 if resets else wanted


def wait_until_done(r: subprocess.Popen, tally: Callable[[], int], startup_timeout: float = 75.0, standstill: float = 30.0) -> bool:
    """Wait for a render process. Blender often hangs hard on the GPU (CPU drops to 0, no frames): if no new frame appears for too long, kill it and return False.
    A GPU reset during the wait kills it and raises: a hang may be retried, a reset may not."""
    before = reports()  # a reset seen before the start is for `blender_count` to judge
    found, moment, waiting = tally(), time.monotonic(), startup_timeout
    try:
        while r.poll() is None:
            time.sleep(.2)
            if reports() - before:
                raise GpuReset(STOPPED)
            if (fresh := tally()) != found:
                found, moment, waiting = fresh, time.monotonic(), standstill
            elif time.monotonic() - moment > waiting:
                return False
        return True
    finally:
        if r.poll() is None:
            r.kill()
            r.wait()


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    """`subprocess.run` with text output captured, for one Blender: refused while the GPU keeps resetting, stopped at the first reset."""
    blender_count()
    before = reports()
    with tempfile.TemporaryFile("w+") as out, tempfile.TemporaryFile("w+") as err:
        r = subprocess.Popen(cmd, stdout=out, stderr=err)
        try:
            while r.poll() is None:
                time.sleep(.2)
                if reports() - before:
                    raise GpuReset(STOPPED)
        finally:
            if r.poll() is None:
                r.kill()
                r.wait()
        out.seek(0)
        err.seek(0)
        return subprocess.CompletedProcess(cmd, r.returncode, out.read(), err.read())
