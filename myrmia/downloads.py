"""Save board results locally on macOS and reveal them without launching their contents."""

import filecmp
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from .artifacts import component

MAC = sys.platform == "darwin"
FOLDER = Path.home() / "Downloads" / "Myrmia"
_lock = threading.Lock()


def _copy(source, save):
    """Reuse identical downloads and leave other files, including symlinks, untouched."""
    name = component(source.name)
    if name.startswith(".") or any(ord(c) < 32 for c in name):
        raise ValueError("Invalid download name")
    if FOLDER.is_symlink():
        raise ValueError("Choose a regular folder for Downloads/Myrmia")
    if save:
        FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)
    for n in range(1, 1001):
        target = FOLDER / (name if n == 1 else f"{source.stem} ({n}){source.suffix}")
        if target.is_symlink():
            continue
        if target.exists():
            if target.is_file() and filecmp.cmp(source, target, shallow=False):
                return target
            continue
        if not save:
            return source
        try:
            fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            continue
        try:
            with os.fdopen(fd, "wb") as out, source.open("rb") as src:
                shutil.copyfileobj(src, out)
        except OSError:
            target.unlink(missing_ok=True)
            raise
        return target
    raise ValueError("Too many files with that name in Downloads/Myrmia")


def handle(source, *, reveal):
    if not MAC:
        raise ValueError("Finder requires a local macOS controller")
    if not source.stat().st_size:
        raise ValueError("This result is empty")
    with _lock:
        target = _copy(source, save=not reveal)
    if reveal:
        try:
            subprocess.run(
                ["/usr/bin/open", "-R", str(target)], check=True, timeout=8, capture_output=True
            )
        except (OSError, subprocess.SubprocessError):
            raise ValueError(f"Finder could not reveal {target}") from None
    return {"name": target.name, "folder": str(target.parent)}
