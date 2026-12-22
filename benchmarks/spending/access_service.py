"""Bounded, recorded loopback requests for the independent log study."""

from contextlib import contextmanager
import http.client
import json
import socket
import threading
import time

from myrmia import admission
from . import probe_transport as probe
from .paper_transport import require


@contextmanager
def connected(connection, deadline, generation, attempted):
    """Interrupt even a response that continually sends just a few bytes."""
    timer = None
    failed = False
    try:
        connection.connect()
        channel = connection.sock
        if generation:
            now = time.monotonic()
            deadline = min(deadline, now + admission.before_post(deadline - now))

        def stop():
            try:
                channel.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        if generation:
            now = time.monotonic()
            deadline = min(deadline, now + admission.before_post(deadline - now))
        timer = threading.Timer(max(0, deadline - time.monotonic()), stop)
        timer.start()
        require(time.monotonic() < deadline, "Expired connection")
        yield channel, deadline
    except BaseException:
        failed = True
        raise
    finally:
        errors = []
        for action in [timer.cancel, connection.close, timer.join] if timer else [connection.close]:
            try:
                action()
            except BaseException as exc:
                errors.append(exc)
                try:
                    action()
                except BaseException as retry:
                    errors.append(retry)
        if errors:
            attempted["cleanup_errors"] = [str(e) for e in errors]
            if not failed:
                raise errors[0]


def exchange(connection, method, path, data, prefix, deadline, attempted):
    with connected(connection, deadline, path == "/v1/chat/completions", attempted) as (
        channel,
        deadline,
    ):
        left = deadline - time.monotonic()
        require(left > 0, "Expired before request")
        probe.save(prefix.with_suffix(".boundary"), dict(when=time.time(), remaining=left))
        left = deadline - time.monotonic()
        require(left > 0, "Expired at request boundary")
        channel.settimeout(left)
        attempted.update(start=time.time(), remaining=left)
        connection.request(method, path, data, {"Content-Type": "application/json"} if data else {})
        with connection.getresponse() as response:
            probe.save(prefix.with_suffix(".status"), response.status)
            chunks = []
            with prefix.with_suffix(".response").open("xb") as f:
                while True:
                    require(time.monotonic() < deadline, "Expired body")
                    chunk = response.read1(65536)
                    if not chunk:
                        break
                    f.write(chunk)
                    chunks.append(chunk)
            require(response.length in (None, 0) and response.status == 200, "Incomplete response")
            require(time.monotonic() < deadline, "Expired reply")
            value = json.loads(b"".join(chunks))
    require(time.monotonic() < deadline, "Expired decoding or cleanup")
    return value


class Endpoint:
    def __init__(self, process, deadline, folder):
        self.process = process
        self.deadline = deadline
        self.folder = folder
        self.count = 0

    def __call__(self, path, data=None, *, cutoff=None):
        deadline = min(self.deadline, cutoff if cutoff is not None else self.deadline)
        require(
            self.process.poll() is None and probe.owns_port(self.process.pid), "Listener changed"
        )
        self.count += 1
        prefix = self.folder / f"wire-{self.count:03}"
        raw = None if data is None else json.dumps(data).encode()
        method = "GET" if raw is None else "POST"
        probe.save(prefix.with_suffix(".json"), dict(path=path, method=method, when=time.time()))
        if raw:
            with prefix.with_suffix(".request").open("xb") as f:
                f.write(raw)
        left = deadline - time.monotonic()
        require(left > 0, "Expired guard request")
        connection = http.client.HTTPConnection("127.0.0.1", probe.PORT, timeout=left)
        attempted = {}
        try:
            result = exchange(connection, method, path, raw, prefix, deadline, attempted)
        finally:
            probe.save(
                prefix.with_suffix(".timing"), dict(attempted=attempted, finished=time.time())
            )
        require(time.monotonic() < deadline, "Expired endpoint")
        return result


def marker():
    import hashlib
    from pathlib import Path
    from .scripted_access import ENDPOINT

    domain = hashlib.sha256(ENDPOINT.encode()).hexdigest()
    return Path.home() / ".cache" / "myrmia" / "service" / (domain + ".0")


def dispatch(folder, history, timeout):
    """Read the already committed intent without touching the running controller."""
    import sqlite3
    from contextlib import closing

    from myrmia.balances import balance
    from myrmia.project_tokens import counts

    path = (folder / "state" / "myrmia.db").resolve()
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
        db.row_factory = sqlite3.Row
        runs = [balance(dict(row)) for row in db.execute("SELECT * FROM runs")]
        [selected] = [
            json.loads(row[0])
            for row in db.execute("SELECT data FROM submission_events WHERE kind='selected'")
        ]
        active = {
            key: (task, worker, kind)
            for key, task, worker, kind in db.execute(
                "SELECT id,task_id,worker_id,kind FROM attempts WHERE status='dispatched'"
            )
        }
        allowances = [
            json.loads(d)
            for (d,) in db.execute(
                "SELECT data FROM submission_events WHERE kind='allowance' ORDER BY id"
            )
        ]
        rows = db.execute(
            "SELECT kind,data FROM submission_events WHERE kind IN ('send','receive','not_sent','transport_error') ORDER BY id"
        ).fetchall()
    require(
        [k for k, _ in rows] == ["send", "receive"] * (len(history) - 1) + ["send"],
        "Unmatched dispatch",
    )
    sends = [json.loads(d) for k, d in rows if k == "send"]
    for i, (_, raw) in enumerate(rows[1::2]):
        event = json.loads(raw)
        response = history[i]["response"]
        require(
            event["call"] == sends[i]["call"]
            and event["role"] == sends[i]["role"]
            and event["identity"] == "match"
            and event["model"] == response["model"]
            and event["finish"] == "stop"
            and event["usage"] == counts(response["usage"])
            and event["content"] == response["choices"][0]["message"]["content"],
            "Prior receipt mismatch",
        )
    send = sends[-1]
    role = send["role"]
    require(
        send["provider"] == "local"
        and selected["worker"] == role["worker"]
        and selected["model"] == role["model"]
        and selected["sole_model"]
        and selected["est_cost_per_call"] == 0
        and not selected["allow_cloud"]
        and (
            (role["kind"] == "draft" and not role.get("attempt"))
            or active.get(role.get("attempt")) == (role.get("task"), role["worker"], role["kind"])
        ),
        "Worker or attempt mismatch",
    )
    allowance = next(a for a in reversed(allowances) if a["role"] == role)
    b = send["balance"]
    if role["kind"] == "draft":
        require(not runs and b["required"] == 3 and "held" not in b, "Planning balance")
    else:
        [durable] = runs
        require(
            durable.items() <= b.items()
            and all(
                durable[k] == 0
                for k in ("charged", "budget", "committed", "remaining", "unpriced_attempts")
            )
            and durable["held"] >= 0,
            "Run balance mismatch",
        )
    planning = 0 if role["kind"] == "draft" else sum(s["role"]["kind"] == "draft" for s in sends)
    require(
        send["call"]
        and 0 < timeout <= send["timeout_s"] <= allowance["seconds"] <= allowance["remaining_s"]
        and allowance["remaining_calls"] == 17 - len(sends)
        and b["ceiling"] == 16 - planning
        and b["dispatched"] == len(sends) - planning
        and b["uncommitted"] + b.get("held", 0) == 16 - len(sends)
        and allowance["mandatory"] == 1 + b.get("held", 0) + b["required"]
        and 0 < allowance["mandatory"] <= allowance["remaining_calls"]
        and allowance["slot_limit"] == 1
        and 0 <= b["required"] <= b["uncommitted"]
        and b["optional"] == b["uncommitted"] - b["required"]
        and not b["shortfall"],
        "Unfunded dispatch",
    )
    require(
        len({s["reservation"] for s in sends}) == len(sends) == len({s["call"] for s in sends}),
        "Reused lease or call",
    )
    require(
        send["reservation"] and marker().read_text() == send["reservation"], "Missing active lease"
    )
    require(send["payload"] == history[-1]["proposed"], "Intent changed")
    return send
