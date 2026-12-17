"""Advisory ownership for the local inference pool shared by Myrmia controllers.

The OS releases a lease on last close. A native worker inherits the descriptor,
so loss of its controller cannot accidentally admit a second controller while
the original native backend still evaluates a batch. The per-controller
bounded semaphore remains responsible for individual slots.
"""

from contextlib import contextmanager
import os
from pathlib import Path
import threading


class InferenceSlots(threading.BoundedSemaphore):
    """Track context-managed occupancy across all controller callback paths."""

    _local = threading.local()

    @classmethod
    def occupied(cls):
        return getattr(cls._local, "depth", 0) > 0

    def __enter__(self):
        acquired = self.acquire()
        self._local.depth = getattr(self._local, "depth", 0) + 1
        return acquired

    def __exit__(self, *args):
        self._local.depth -= 1
        self.release()


class Pool:
    def __init__(self, path=None):
        self.path = path or Path.home() / ".cache" / "myrmia" / "local-inference.lock"
        self.lock = threading.Lock()
        self.fd = None
        self.references = 0

    @contextmanager
    def reserve(self):
        import fcntl

        with self.lock:
            if self.fd is None:
                self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                fd = os.open(self.path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError as exc:
                    os.close(fd)
                    raise ValueError(
                        "The local inference pool is in use by another controller. Resume when it is idle."
                    ) from exc
                self.fd = fd
            self.references += 1
        try:
            yield self.fd
        finally:
            with self.lock:
                self.references -= 1
                if not self.references:
                    os.close(self.fd)
                    self.fd = None
