#!/usr/bin/env python3
"""Resource headroom gate and Btrfs CoW seat cloning for multi-seat Studio boxes.

# owner(2026-12-16): "be careful with my pc resources ... keep it up, just dont crash my desktop"
# owner(2026-12-19): "Yes + Go ahead with all those weight cuts"
"""

from __future__ import annotations

import fcntl
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

LOCK_RE = re.compile(r"^studio-seat([2-9]\d*)\.lock$")
DEFAULT_MIN_VRAM_GB = 4.0
DEFAULT_MIN_RAM_GB = 8.0
DEFAULT_MAX_CONCURRENT = 2


def vram_headroom_gb(drm_root: Path = Path("/sys/class/drm")) -> tuple[float | None, float | None]:
    """Return (free_gb, total_gb) from DRM sysfs or nvidia-smi, or (None, None) if unavailable."""
    best_total = -1
    best_free: float | None = None
    try:
        for total_path in sorted(drm_root.glob("card*/device/mem_info_vram_total")):
            used_path = total_path.with_name("mem_info_vram_used")
            if not used_path.is_file():
                continue
            total_b = int(total_path.read_text(encoding="utf-8").strip())
            used_b = int(used_path.read_text(encoding="utf-8").strip())
            if total_b > best_total:
                best_total = total_b
                best_free = max(0.0, (total_b - used_b) / (1024**3))
    except (OSError, ValueError):
        pass
    if best_total > 0 and best_free is not None:
        return best_free, best_total / (1024**3)
    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=memory.free,memory.total", "--format=csv,noheader,nounits"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
            first = out.strip().splitlines()[0]
            free_mb, total_mb = (float(part.strip()) for part in first.split(",")[:2])
            return free_mb / 1024.0, total_mb / 1024.0
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            pass
    return None, None


def ram_available_gb(meminfo_path: Path = Path("/proc/meminfo")) -> float | None:
    """Return MemAvailable in GiB parsed from /proc/meminfo, or None if unavailable."""
    try:
        for line in meminfo_path.read_text(encoding="utf-8").splitlines():
            if line.startswith("MemAvailable:"):
                kb = float(line.split()[1])
                return kb / (1024 * 1024)
    except (OSError, ValueError, IndexError):
        pass
    return None


def _is_locked(path: Path) -> bool:
    try:
        with open(path, "a") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
            fcntl.flock(handle, fcntl.LOCK_UN)
            return False
    except OSError:
        return False


def active_boxed_seats(root: Path, current_seat: int | None = None) -> int:
    """Count non-current boxed seats (studio-seat2+.lock) currently locked without stealing locks."""
    if not root.is_dir():
        return 0
    count = 0
    try:
        entries = sorted(root.iterdir())
    except OSError:
        return 0
    for entry in entries:
        match = LOCK_RE.match(entry.name)
        if not match:
            continue
        seat_num = int(match.group(1))
        if current_seat is not None and seat_num == current_seat:
            continue
        if _is_locked(entry):
            count += 1
    return count


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return float(raw)


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return int(raw)


def wait_for_resource_headroom(
    root: Path,
    seat_num: int,
    deadline: float,
    min_vram_gb: float = DEFAULT_MIN_VRAM_GB,
    min_ram_gb: float = DEFAULT_MIN_RAM_GB,
    max_concurrent: int = DEFAULT_MAX_CONCURRENT,
    poll_sec: float = 2.0,
    vram_fn: Callable[[], tuple[float | None, float | None]] | None = None,
    ram_fn: Callable[[], float | None] | None = None,
    active_fn: Callable[[Path, int | None], int] | None = None,
) -> None:
    """Block before spawning a second boxed Studio until concurrency, VRAM, and RAM clear.

    # owner(2026-12-16): "be careful with my pc resources ... keep it up, just dont crash my desktop"
    # owner(2026-12-19): "Yes + Go ahead with all those weight cuts"
    """
    if min_vram_gb == DEFAULT_MIN_VRAM_GB:
        min_vram_gb = _env_float("STUDIO_MIN_VRAM_GB", DEFAULT_MIN_VRAM_GB)
    if min_ram_gb == DEFAULT_MIN_RAM_GB:
        min_ram_gb = _env_float("STUDIO_MIN_RAM_GB", DEFAULT_MIN_RAM_GB)
    if max_concurrent == DEFAULT_MAX_CONCURRENT:
        max_concurrent = _env_int("STUDIO_MAX_CONCURRENT", DEFAULT_MAX_CONCURRENT)
    get_vram = vram_fn or vram_headroom_gb
    get_ram = ram_fn or ram_available_gb
    get_active = active_fn or active_boxed_seats

    last_msg: str | None = None
    while True:
        active = get_active(root, seat_num)
        if active == 0:
            return
        free_vram, _total_vram = get_vram()
        free_ram = get_ram()
        reasons: list[str] = []
        if active >= max_concurrent:
            reasons.append(f"active={active}>={max_concurrent}")
        if free_vram is not None and free_vram < min_vram_gb:
            reasons.append(f"vram={free_vram:.1f}G<{min_vram_gb:.1f}G")
        if free_ram is not None and free_ram < min_ram_gb:
            reasons.append(f"ram={free_ram:.1f}G<{min_ram_gb:.1f}G")
        if not reasons:
            return
        msg = f"studio_seat: seat {seat_num} waiting for resource headroom ({', '.join(reasons)})"
        if msg != last_msg:
            print(msg, file=sys.stderr, flush=True)
            last_msg = msg
        if time.monotonic() >= deadline:
            raise TimeoutError(msg)
        time.sleep(poll_sec)


def clone_seat_from_seat2(seat_num: int, vinegar_data: Path, root: Path) -> Path:
    """Clone seat2/vinegar into seat{seat_num}/vinegar using Btrfs CoW reflinks while seat2 is idle.

    WARNING: the cloned prefix initially shares seat2's OAuth2 refresh token. Sign the new seat into a
    separate Roblox account before launching both seats (reusing a rotated refresh token revokes the family).
    """
    if isinstance(seat_num, bool) or not isinstance(seat_num, int) or seat_num < 3:
        raise ValueError(f"seat_num must be an integer >= 3 (got {seat_num!r})")
    src = vinegar_data / "seat2" / "vinegar"
    if not src.is_dir():
        raise FileNotFoundError(f"source seat 2 prefix missing: {src}")
    dst_parent = vinegar_data / f"seat{seat_num}"
    dst = dst_parent / "vinegar"
    tmp = dst_parent / "vinegar.tmp"
    if dst.exists():
        raise FileExistsError(f"target seat {seat_num} already exists: {dst}")
    root.mkdir(parents=True, exist_ok=True)
    lock_path = root / "studio-seat2.lock"
    with open(lock_path, "a") as seat2_lock:
        try:
            fcntl.flock(seat2_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("seat 2 is currently locked/busy; wait until idle before cloning") from exc
        dst_parent.mkdir(parents=True, exist_ok=True)
        if tmp.exists():
            shutil.rmtree(tmp)
        try:
            subprocess.run(["cp", "-a", "--reflink=auto", str(src), str(tmp)], check=True)
            tmp.rename(dst)
        except BaseException:
            if tmp.exists():
                shutil.rmtree(tmp, ignore_errors=True)
            raise
    return dst
