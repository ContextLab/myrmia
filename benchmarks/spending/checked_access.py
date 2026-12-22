"""Check scripted project access against live metadata. Never send chat to the server."""

from contextlib import contextmanager
import hashlib
import json
import signal
from pathlib import Path
import sys
import time
from unittest.mock import patch

from myrmia import Client, DocumentOptions, documents
from myrmia.workers import openai_compat as chat

from . import measured_access, probe_transport as probe, project_fit, scripted_access as sim
from .paper_transport import require

BASE = Path(__file__).resolve().parents[2] / "plans/allocation/project-token-fit-results"
ROOT = sim.ENDPOINT[:-3]


class Expired(BaseException):
    """Abort the entire trial even inside a handler for normal transport failures."""


def load(path):
    return json.loads(path.read_text())


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def reference(archive, fit):
    original = load(BASE / "freeze.json")
    for name, hashed in original["inputs"].items():
        source = fit if name.endswith("-spaced.json") else archive
        require(probe.sha(source / name) == hashed, "Input changed")
    rows = load(BASE / "counts.json")["rows"]
    histories = list(project_fit.inputs(archive, fit, False))
    require(len(rows) == len(histories) == 40, "History count")
    paths = {}
    for i, (key, role, call, messages) in enumerate(histories):
        row = rows[i]

        def wire(n, ext):
            return load(fit / f"wire-{n:02}.{ext}")

        start = 6 + i * 4
        for n, path in [(start, "/apply-template"), (start + 1, "/tokenize")]:
            require(
                wire(n, "json") == dict(path=path, method="POST") and wire(n, "status") == 200,
                "Wrong archived endpoint",
            )
        prompt = wire(start, "response")["prompt"]
        tokens = wire(start + 1, "response")["tokens"]
        require(
            call["temperature"] == (0.2 if key.startswith("client") and role != "planner" else 0)
            and row["path"] == key
            and row["role"] == role
            and wire(start, "request") == dict(messages=messages)
            and wire(start + 1, "request")["add_special"] is False
            and wire(start + 1, "request")["parse_special"] is True
            and wire(start + 1, "request")
            == dict(content=prompt, add_special=False, parse_special=True)
            and len(tokens) == row["cumulative"]["tokens"],
            "Archived template mismatch",
        )
        paths.setdefault(key, []).append(
            dict(messages=digest(messages), render=digest([prompt, tokens]))
        )
        if role == "writer-3":
            pair = messages[-2:]
        if role == "checker":
            paths[key].append(dict(messages=digest(messages + pair)))
    paths["missing"] = paths["client"][:-1]
    require(sum(map(len, paths.values())) == 50, "Wrong path lengths")
    return paths


def manifest(archive, fit):
    data = probe.manifest()
    del data["messages"]
    for path in (
        Path(__file__),
        Path(sim.__file__),
        Path(measured_access.__file__),
        Path(project_fit.__file__),
        project_fit.BASELINE,
        BASE / "counts.json",
        BASE / "freeze.json",
        BASE.parent / "checked-project-access.md",
    ):
        data["scripts"][path.name] = probe.sha(path)
    for path in [*sorted(Path("myrmia").rglob("*.py")), Path(__file__).with_name("direct.txt")]:
        data["scripts"][str(path.relative_to(Path.cwd()) if path.is_absolute() else path)] = (
            probe.sha(path)
        )
    data["paths"] = reference(archive, fit)
    return data


def validate_service(props):
    context = props["default_generation_settings"]["n_ctx"]
    slots = props["total_slots"]
    require(
        props["model_alias"] == str(probe.MODEL)
        and type(context) is int
        and context == 4096
        and type(slots) is int
        and slots == 1,
        "Wrong service",
    )


class Observer(sim.Simulated):
    """Pass metering through unchanged and check it before each fake reply."""

    def __init__(self, replies, folder, expected, guard_rpc, pid, deadline, client):
        super().__init__(replies, True)
        self.folder = folder
        self.expected = expected
        self.guard_rpc = guard_rpc
        self.guard.deadline = deadline
        self.pid = pid
        self.client = client
        self.measurements = []
        self.calls = 0
        self.pending = None
        self.stopped = False

    def check(self):
        require(
            not self.stopped
            and time.monotonic() < self.guard.deadline
            and probe.owns_port(self.pid),
            "Service stopped or changed",
        )

    def metadata(self, func, url, body, headers, timeout):
        self.check()
        self.stopped = True
        require(not headers and timeout > 0, "Unexpected metadata settings")
        allowed = ("/props", "/slots") if body is None else ("/apply-template", "/tokenize")
        require(url in [ROOT + p for p in allowed], "Unexpected metadata destination")
        if url.endswith("/apply-template"):
            require(
                self.pending is None
                and isinstance(body, dict)
                and set(body) == {"messages"}
                and isinstance(body["messages"], list)
                and body["messages"]
                and all(
                    isinstance(m, dict)
                    and set(m) == {"role", "content"}
                    and m["role"] in ("user", "assistant", "system")
                    and isinstance(m["content"], str)
                    for m in body["messages"]
                ),
                "Bad template request",
            )
        elif url.endswith("/tokenize"):
            require(
                self.pending is not None
                and isinstance(body, dict)
                and set(body) == {"content", "add_special", "parse_special"}
                and body["add_special"] is False
                and body["parse_special"] is True
                and body["content"] == self.pending[1],
                "Caller tokenization flags",
            )
        self.calls += 1
        n = self.calls
        probe.save(self.folder / f"caller-{n}.json", dict(url=url, body=body))
        args = (url,) if body is None else (url, body)
        result = func(*args, timeout=min(timeout, self.guard.deadline - time.monotonic()))
        probe.save(self.folder / f"received-{n}.json", result)
        if url.endswith("/apply-template"):
            require(self.pending is None, "Unfinished template")
            self.pending = (body["messages"], result["prompt"])
        elif url.endswith("/tokenize"):
            messages, prompt = self.pending
            require(
                body == dict(content=prompt, add_special=False, parse_special=True),
                "Caller tokenization flags",
            )
            self.measurements.append((digest(messages), digest([prompt, result["tokens"]])))
            self.pending = None
        elif url.endswith("/props"):
            validate_service(result)
        self.stopped = False
        self.check()
        return result

    def reject_post(self):
        self.stopped = True
        raise ValueError("Unexpected POST headers or empty payload")

    @contextmanager
    def capture(self):
        get, post = chat._get_json, chat._post_json

        def observe_get(url, headers=None, timeout=30):
            return self.metadata(get, url, None, headers, timeout)

        def observe_post(url, payload, headers=None, timeout=120):
            if headers or payload is None:
                self.reject_post()
            if url == sim.ENDPOINT + "/chat/completions":
                return self(url, payload, headers, timeout)
            return self.metadata(post, url, payload, headers, timeout)

        with (
            patch.object(chat, "_get_json", observe_get),
            patch.object(documents, "_get_json", observe_get),
            patch.object(chat, "_post_json", observe_post),
        ):
            yield

    def rpc(self, path, data=None):
        self.check()
        if path != "/v1/chat/completions":
            require(path in ("/props", "/apply-template", "/tokenize"), "Unexpected guard path")
            return self.guard_rpc(path, data)
        index = len(self.sent)
        intent = self.history[-1]["request"]
        expected = self.expected[index]
        self.count = len(intent["tokens"])
        actual = (digest(data["messages"]), digest([intent["rendered"], intent["tokens"]]))
        require(
            actual[0] == expected["messages"] and actual[1] == expected.get("render", actual[1]),
            "Reference changed",
        )
        require(
            self.measurements and self.pending is None and self.measurements[-1] == actual,
            "Caller and guard disagree",
        )
        self.measurements.clear()
        ceiling = ([1800] + [4096] * 6 + [1024] * 2)[index] if self.client else 1800
        require(
            intent["original"]["temperature"] == (0.2 if self.client and index > 0 else 0)
            and intent["original"]["max_tokens"] == min(ceiling, 4096 - 1 - 256 - self.count)
            and self.count + 1 + 256 + 512 <= 4096,
            "Unexpected generation limit",
        )
        # Simulated.rpc repeats admission.before_post on this same dispatch thread.
        return super().rpc(path, data)


def workflow(
    observer,
    commands,
    help_text,
    sample,
    *,
    fixture=sim.BAY,
    common_parser=False,
    record=None,
    on_error=None,
):
    with observer.capture():
        if not observer.client:
            return sim.direct(
                commands,
                help_text,
                sample,
                True,
                measured=observer,
                source=fixture,
                common_parser=common_parser,
                record=record,
                on_error=on_error,
            )
        folder = observer.folder
        source = folder / "source"
        source.mkdir()
        (source / "log.txt").write_bytes(fixture.log.encode())
        with Client(folder / "state") as client:
            worker = client.add_worker(str(probe.MODEL), endpoint=sim.ENDPOINT)
            try:
                result = dict(
                    text=client.ask(
                        fixture.question,
                        worker=worker,
                        project=source,
                        documents=DocumentOptions(context=4096),
                        sole_model=True,
                        project_tokenizer="llama.cpp",
                    )
                )
            except BaseException as exc:
                if on_error:
                    on_error(exc)
                if not isinstance(exc, Exception) or not client.submissions():
                    raise
                result = dict(error=type(exc).__name__, detail=str(exc))
            [sub] = client.submissions()
            trace = client.trace(sub["id"])
            require(client.original(sub["id"], "log.txt") == fixture.log.encode(), "Source changed")
        return dict(result=result, trace=trace, requests=observer.history, sent=observer.sent)


def run(archive, fit, folder, deadline):
    frozen = load(folder / "freeze.json")
    current = manifest(archive, fit)
    require(current == frozen and list(current["paths"]) == list(frozen["paths"]), "Freeze changed")
    expected = sim.results(load(archive / "client-observe.json"))
    sample = short = full = None
    results = {}
    leases = []
    with probe.service(folder, deadline) as (guard_rpc, log):
        validate_service(load(folder / "props.json"))
        pid = load(folder / "start.json")["pid"]
        for name, rows in frozen["paths"].items():
            target = folder / name
            target.mkdir()
            missing = name == "missing"
            client = missing or name.startswith("client")
            commands = (
                sim.TOOLS
                if not name.endswith("-spaced")
                else ["MYRMIA " + json.dumps(json.loads(c[7:])) for c in sim.TOOLS]
            )
            replies = [*commands, sim.ANSWER]
            if client:
                replies = [sim.DRAFT, *replies, *([] if missing else [commands[2]]), sim.APPROVE]
            require(len(replies) == len(rows), "Bad role schedule")
            observer = Observer(replies, target, rows, guard_rpc, pid, deadline, client)
            try:
                case = workflow(
                    observer, commands, short if name.startswith("direct-short") else full, sample
                )
                probe.save(target / "case.json", case)
                observer.check()
                summary = measured_access.verify(
                    case, commands, expected, is_client=client, missing=missing
                )
                require(
                    len(observer.guard.receipts) == len(rows) and not observer.guard.stopped,
                    "Incomplete receipts",
                )
                if client:
                    leases.extend(
                        e["data"]["reservation"]
                        for e in case["trace"]["events"]
                        if e["kind"] == "send"
                    )
                    require(all(leases) and len(set(leases)) == len(leases), "Missing reservation")
                    short, sample = sim.view(case["sent"][0])
                    full, _ = sim.view(case["sent"][1])
                results[name] = dict(
                    summary=summary,
                    rendered=[x[0] for x in observer.guard.receipts],
                    metadata=observer.calls,
                )
                require(time.monotonic() < deadline, "Deadline")
            finally:
                probe.save(target / "history.json", observer.history)
    text = log.read_text(errors="replace")
    require(
        len(leases) == 26
        and "listening on" in text
        and "launch_slot" not in text
        and "release:" not in text
        and time.monotonic() < deadline,
        "Unexpected generation or incomplete check",
    )
    probe.save(
        folder / "results.json", dict(simulated_replies=True, leases=len(leases), paths=results)
    )


def main(action, archive, fit, folder):
    archive, fit, folder = map(Path, (archive, fit, folder))
    if action == "freeze":
        folder.mkdir(mode=0o700)
        probe.save(folder / "freeze.json", manifest(archive, fit))
    elif action == "run":
        with (folder / "attempt").open("x"):

            def expired(*_):
                raise Expired("Outer experiment deadline expired")

            previous = signal.signal(signal.SIGALRM, expired)
            deadline = time.monotonic() + 600
            signal.setitimer(signal.ITIMER_REAL, 600)
            try:
                run(archive, fit, folder, deadline)
            except BaseException as e:
                probe.save(folder / "stop.json", dict(error=type(e).__name__, reason=str(e)))
                raise
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
                signal.signal(signal.SIGALRM, previous)
    else:
        raise ValueError("Expected freeze or run")


if __name__ == "__main__":
    main(*sys.argv[1:])
