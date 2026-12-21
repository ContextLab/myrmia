"""Advisory ownership for the local inference pool shared by Myrmia controllers.

The OS releases a lease on last close. A native worker inherits the descriptor,
so loss of its controller cannot accidentally admit a second controller while
the original native backend still evaluates a batch. The per-controller
bounded semaphore remains responsible for individual slots.
"""

from contextlib import contextmanager
import errno
import urllib.error
import os
import http.client
from pathlib import Path
import threading


_transport = threading.local()


def interrupted(exc):
    """A failed exchange can leave inference running even after the socket closes."""
    if isinstance(exc, urllib.error.HTTPError):
        # A gateway can lose an upstream response while inference continues.
        return exc.code in (502, 504)
    if isinstance(exc, urllib.error.URLError):
        exc = exc.reason
    if isinstance(exc, (http.client.InvalidURL, ConnectionRefusedError)):
        return False
    return isinstance(exc, (TimeoutError, ConnectionError, http.client.HTTPException)) or (
        isinstance(exc, OSError)
        and exc.errno in {errno.ENETRESET, errno.ENETDOWN, errno.ENOTCONN, errno.ESHUTDOWN}
    )


def before_post(timeout):
    """Repeat the dispatch check after request serialization and opener setup."""
    available = getattr(_transport, "available", None)
    return min(timeout, available()) if available else timeout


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


def occupancy_observation():
    """The local lease can be fresh or follow a check of an interrupted request."""
    return getattr(_transport, "observation", None)


class QueueStop(ValueError):
    """No slot was acquired. Never retry a preceding turn as a crashed producer."""


class OccupancyError(ValueError):
    """A failed lease can report observations, never continuous activity."""

    def __init__(self, message, busy_observations, unknown=False, *, idle_confirmed=False):
        super().__init__(message)
        self.busy_observations = busy_observations
        self.unknown = unknown
        self.idle_confirmed = idle_confirmed


class Capacity:
    """Serialize local sends, even across state directories using the same account.

    A locked descriptor represents active service. A nonempty, unlocked marker
    represents a lost controller or indeterminate service, never a free slot.
    """

    def __init__(self, slots=1, directory=None):
        self.slots = slots
        self._review = threading.local()
        self.directory = directory or Path.home() / ".cache" / "myrmia" / "service"

    @contextmanager
    def review_handoff(self, endpoint):
        """Keep one lane between a final producer reply and its synchronous check.

        No inference semaphore or pool lease spans the gap. The reviewer
        consumes the descriptor and records a fresh intent for its own send.
        """

        def hold():
            fd = getattr(_transport, "lease", None)
            if fd is not None:
                self._review.pending = (endpoint, os.dup(fd))

        try:
            yield hold
        finally:
            if pending := getattr(self._review, "pending", None):
                del self._review.pending
                os.close(pending[1])

    @staticmethod
    def _idle(endpoint, timeout):
        from urllib.parse import urlsplit
        from .workers.openai_compat import _get_json

        url = urlsplit(endpoint)
        if url.hostname not in ("127.0.0.1", "localhost") or not endpoint.endswith("/v1"):
            return None
        try:
            rows = bounded(lambda: _get_json(endpoint[:-3] + "/slots", timeout=timeout), timeout)
            if (
                not isinstance(rows, list)
                or not rows
                or not all(
                    isinstance(row, dict) and type(row.get("is_processing")) is bool for row in rows
                )
            ):
                return None
            return all(not row["is_processing"] for row in rows)
        except (OSError, ValueError, TypeError):
            return None

    @contextmanager
    def lease(self, endpoint, timeout, stopped):
        import fcntl
        import hashlib
        import time
        import uuid

        until = time.monotonic() + timeout
        domain = hashlib.sha256(
            endpoint.replace("://localhost:", "://127.0.0.1:").rstrip("/").encode()
        ).hexdigest()
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        busy = 0
        while time.monotonic() < until and not stopped():
            for lane in range(self.slots):
                pending = getattr(self._review, "pending", None)
                if pending and pending[0] == endpoint:
                    del self._review.pending
                    fd = pending[1]
                else:
                    fd = os.open(
                        self.directory / f"{domain}.{lane}",
                        os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW,
                        0o600,
                    )
                try:
                    try:
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        continue
                    checked = bool(os.fstat(fd).st_size)
                    if checked:
                        idle = self._idle(endpoint, max(0.001, min(1, until - time.monotonic())))
                        if idle is False:
                            busy += 1
                            continue
                        if idle is None:
                            raise OccupancyError(
                                "Previous inference may still be active. Reconcile server occupancy before retrying.",
                                busy,
                                unknown=True,
                            )
                    if time.monotonic() >= until or stopped():
                        raise OccupancyError(
                            "Stopped while queued for inference", busy, idle_confirmed=checked
                        )
                    token = uuid.uuid4().hex
                    os.ftruncate(fd, 0)
                    os.lseek(fd, 0, os.SEEK_SET)
                    os.write(fd, token.encode())
                    os.fsync(fd)
                    try:
                        previous = getattr(_transport, "lease", None)
                        prior = occupancy_observation()
                        _transport.observation = dict(
                            busy_observations=busy, idle_confirmed=checked
                        )
                        _transport.lease = fd
                        try:
                            yield token
                        finally:
                            _transport.observation = prior
                            _transport.lease = previous
                    except Exception as exc:
                        if interrupted(exc):
                            raise
                        os.ftruncate(fd, 0)
                        raise
                    else:
                        os.ftruncate(fd, 0)
                    return
                finally:
                    os.close(fd)
            time.sleep(min(0.2 if busy else 0.025, max(0, until - time.monotonic())))
        if busy and stopped():
            raise OccupancyError("Stopped while queued for inference", busy)
        if busy:
            raise OccupancyError(
                "Previous inference observed active. No slot acquired by the queue deadline.", busy
            )
        raise ValueError("Stopped while queued for inference")


@contextmanager
def acquire(slots, timeout, stopped):
    """Unlike semaphore.__enter__, this wait ends on halt or deadline."""
    import time

    end = time.monotonic() + timeout
    while not stopped():
        left = end - time.monotonic()
        if left <= 0:
            break
        if slots.acquire(timeout=min(0.05, left)):
            slots._local.depth = getattr(slots._local, "depth", 0) + 1
            try:
                yield
            finally:
                slots._local.depth -= 1
                slots.release()
            return
    raise ValueError("Stopped while queued for inference")


def bounded(operation, timeout, stopped=lambda: False):
    """Wait at most one elapsed deadline, including trickling HTTP responses.

    Only transport work runs in this thread. A late result has no reference to
    the controller's completion or publishing callbacks.
    """
    import time
    from concurrent.futures import Future

    done = Future()
    until = time.monotonic() + timeout

    def run():
        if not done.set_running_or_notify_cancel():
            return
        try:
            if time.monotonic() >= until:
                raise TimeoutError("Transport cutoff")
            done.set_result(operation())
        except BaseException as exc:
            done.set_exception(exc)

    if stopped() or time.monotonic() >= until:
        raise TimeoutError("Transport stopped before dispatch")
    thread = threading.Thread(target=run, daemon=True, name="myrmia-transport")
    thread.start()
    while True:
        left = until - time.monotonic()
        if left <= 0 or stopped():
            done.cancel()
            raise TimeoutError("Operation stopped before the protected remainder")
        if done.done():
            return done.result()
        thread.join(min(left, 0.1))


class NotSent(ValueError):
    """The transport never acquired permission to start."""


def transmit(operation, cutoff, remaining, stopped, cancelled, *, blocked=None):
    """Keep the durable intent on uncertainty. Reconcile only a proven non-send."""
    import time
    from concurrent.futures import Future

    gate = Future()
    # A sender can outlive the caller's lease context. Keep the advisory
    # lock until the sender exits, even if /slots looks idle.
    fd = getattr(_transport, "lease", None)
    hold = os.dup(fd) if fd is not None else None

    def available():
        start = time.monotonic()
        wall = remaining() if remaining else None
        deadline = min(cutoff, start + wall) if wall is not None else cutoff
        if time.monotonic() >= deadline or stopped():
            raise NotSent("Stopped before send at the dispatch deadline")
        # The clock checkpoint can contend with a sibling's failure. Check
        # the dependency after the checkpoint, only at the send gate.
        if blocked and blocked():
            raise NotSent("Required document work stopped before send")
        left = deadline - time.monotonic()
        if left <= 0:
            raise NotSent("Stopped before send at the dispatch deadline")
        return left

    def send():
        timeout = available()
        if not gate.set_running_or_notify_cancel():
            raise NotSent("Cancelled before send")
        try:
            _transport.available = available
            return operation(timeout)
        finally:
            del _transport.available
            if hold is not None:
                os.close(hold)

    try:
        return bounded(send, available(), stopped)
    except Exception as exc:
        if gate.cancel():
            # No running transport can now race this rollback, even if the
            # watchdog returned while the dispatch thread was starting up.
            if hold is not None:
                os.close(hold)
            cancelled()
            raise NotSent(str(exc)) from exc
        if isinstance(exc, NotSent):
            cancelled()
        raise


def metadata(call, *args, timeout, remaining=None, stopped=lambda: False, **kw):
    """Bound metadata requests, including the body, by the same intake clock."""
    if not remaining:
        from .submission import current

        session = current.get()
        remaining = session.remaining if session else None
    if remaining:
        left = remaining()
        if left is not None:
            timeout = min(timeout, left)
    return bounded(lambda: call(*args, timeout=timeout, **kw), timeout, stopped)
