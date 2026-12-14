"""Read-only host measurements. Also runs over SSH with stock Python 3.6+."""

import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

GIB = 1024**3


def _memory():
    if sys.platform == "darwin":
        raw = subprocess.check_output(["/usr/bin/vm_stat"], timeout=5).decode()
        page = int(re.search(r"page size of (\d+)", raw)[1])
        pages = sum(int(n) for n in re.findall(r"Pages (?:free|inactive):\s+(\d+)", raw))
        return page * pages
    data = Path("/proc/meminfo").read_text()
    free = int(re.search(r"MemAvailable:\s+(\d+)", data)[1]) * 1024
    for folder, limit, used in [
        ("/sys/fs/cgroup", "memory.max", "memory.current"),
        ("/sys/fs/cgroup/memory", "memory.limit_in_bytes", "memory.usage_in_bytes"),
    ]:
        try:
            cap = int(Path(folder, limit).read_text())
            free = min(free, max(0, cap - int(Path(folder, used).read_text())))
        except (ValueError, OSError):
            pass
    return free


def _gpus():
    try:
        rows = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=index,name,memory.free", "--format=csv,noheader,nounits"],
            timeout=6,
            stderr=subprocess.DEVNULL,
        ).decode()
    except (OSError, subprocess.TimeoutExpired):
        return []
    visible = os.environ.get("CUDA_VISIBLE_DEVICES")
    result = []
    for row in rows.splitlines():
        index, name, free = [s.strip() for s in row.split(",")]
        if visible is not None and index not in visible.split(","):
            continue
        if free.isdigit():
            result.append(dict(name=name, free=int(free) * 1024**2))
    return result


def hardware(folder=None):
    folder = Path(folder or Path.home()).expanduser()
    while not folder.exists():
        folder = folder.parent
    return dict(
        system=platform.system(),
        arch=platform.machine(),
        ram=_memory(),
        disk=shutil.disk_usage(str(folder)).free,
        gpus=_gpus(),
    )
