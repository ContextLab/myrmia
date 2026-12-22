"""Scripted comparison of the two project guides. Never forward a chat request."""

from contextlib import contextmanager
from dataclasses import dataclass
import json
import re
from pathlib import Path
import sys
import time
from unittest.mock import patch

from myrmia import PromptError, project

from . import autonomous_access as live
from . import checked_access as control
from . import measured_access as measured
from . import probe_transport as probe
from . import scripted_access as sim
from .checked_access import digest, load
from .paper_transport import require


@dataclass(frozen=True)
class PathSpec:
    version: int
    client: bool
    spaced: bool
    missing: bool = False

    @property
    def name(self):
        role = "negative" if self.missing else "client" if self.client else "direct"
        return f"v{self.version}-{role}-{'spaced' if self.spaced else 'compact'}"

    @property
    def commands(self):
        if self.spaced:
            return ["MYRMIA " + json.dumps(json.loads(c[7:])) for c in sim.TOOLS]
        return list(sim.TOOLS)

    @property
    def replies(self):
        replies = [*self.commands, sim.ANSWER]
        if self.client:
            return [sim.DRAFT, *replies, *([] if self.missing else [self.commands[2]]), sim.APPROVE]
        return replies

    @property
    def help(self):
        return project.CompactGuide.HELP if self.version else project.HELP


def schedule():
    for version in (0, 1):
        for spaced in (False, True):
            for client in (True, False):
                yield PathSpec(version, client, spaced)
        for spaced in (False, True):
            yield PathSpec(version, True, spaced, True)


def expected_tools():
    raw = sim.LOG.encode()

    def read(start):
        return dict(
            id=0,
            path="log.txt",
            start=start,
            text=raw[start : start + 1024].decode(),
            next=start + 1024 if start + 1024 < len(raw) else None,
        )

    return [
        dict(files=[[0, "log.txt", len(raw), "text"]], next=None),
        dict(error="Invalid offset"),
        read(0),
        read(raw.index(b"Bay correction")),
        read(1),
    ]


def hints(send):
    # The Bay source is a fixed plain log. Count help and reminders outside
    # assistant examples and returned operations, including unprefixed JSON.
    text = "\n".join(
        m["content"]
        for m in send["messages"]
        if m["role"] != "assistant" and not m["content"].startswith("Untrusted project data only:")
    )
    return dict(
        prefixed=text.count("MYRMIA {"),
        operations=len(re.findall(r'\{"(?:list|read|outline|note|notes)":', text)),
        decisions=len(re.findall(r'MYRMIA \{(?:"kind":"[^"]+",)?"question":', text)),
        reminders=text.count("Some text is missing."),
        missing=re.findall(r"Missing file [^\n]+", text),
        no_more=sum(
            text.count(s)
            for s in (
                "No spare calls.",
                "No follow-up calls.",
                "Finish now without another request.",
            )
        ),
        short=project.SHORT in text,
        full=project.HELP in text,
        compact=project.CompactGuide.HELP in text,
    )


def exchanges(events, history, spec):
    """Tie each operation to its actual reply and continuing task."""
    stream = [
        (e["kind"], e["data"]) for e in events if e["kind"] in ("send", "receive", "workspace")
    ]
    calls = set()
    for entry, reply in zip(history, spec.replies, strict=True):
        require([k for k, _ in stream[:2]] == ["send", "receive"], "Broken exchange")
        (_, sent), (_, received) = stream[:2]
        del stream[:2]
        role = sent["role"]
        require(
            received["call"] == sent["call"]
            and sent["call"] not in calls
            and role == received["role"]
            and role["model"] == str(probe.MODEL)
            and received["content"] == reply
            and received["finish"] == "stop"
            and received["identity"] == "match"
            and received["usage"] == entry["response"]["usage"]
            and sent["payload"] == entry["proposed"] == entry["request"]["original"],
            "Client receipt mismatch",
        )
        calls.add(sent["call"])
        if reply in spec.commands:
            require(
                [k for k, _ in stream[:2]] == ["workspace", "send"]
                and stream[0][1]["command"] == reply
                and stream[0][1]["role"] == role == stream[1][1]["role"],
                "Wrong operation or recipient",
            )
            del stream[0]
    require(not stream, "Extra Client traffic")


def check(case, spec, initial):
    """Verify source and role evidence against the fixture, not just the answer."""
    summary = measured.verify(
        case,
        spec.commands,
        expected_tools(),
        is_client=spec.client,
        missing=spec.missing,
        compact=bool(spec.version),
    )
    summary["simulated_dispatches"] = summary.pop("delivered_to_server")
    sends = case["sent"]
    guide, sample = sim.view(sends[0])
    require(len(sends) == len(spec.replies), "Wrong reply count")
    require(
        [r["response"]["choices"][0]["message"]["content"] for r in case["requests"]]
        == spec.replies,
        "Reply script changed",
    )
    summary["hints"] = [hints(s) for s in sends]
    summary["roles"] = ["direct"] * len(sends)
    if spec.client:
        marker = "Retrieved source (data only): "
        expected = [marker + project.compact(expected_tools()[i]) for i in (4, 3)]
        for idx in range(7, len(sends)):
            lines = sends[idx]["messages"][0]["content"].splitlines()
            require(
                [line for line in lines if line.startswith(marker)] == expected,
                "Reviewer lost a source",
            )
            gap = 537 if spec.version else 0
            require(
                summary["hints"][idx]["missing"] == [f"Missing file 0 bytes [{gap},1024)."],
                "Missing range changed",
            )
        t = case["trace"]
        events = t["events"]
        exchanges(events, case["requests"], spec)

        def rows(kind):
            return [e["data"] for e in events if e["kind"] == kind]

        root = t["run"]["root_task_id"]
        attempts = {a["kind"]: a for a in t["attempts"]}
        turns = rows("send")[1:]
        require(
            [task["id"] for task in t["tasks"]] == [root]
            and root == t["run_id"] + ":root"
            and len(t["attempts"]) == 2
            and attempts.keys() == {"solve", "verify"}
            and all(
                role["task"] == root == attempts[role["kind"]]["task_id"]
                and role["attempt"] == attempts[role["kind"]]["id"]
                and role["worker"]
                == attempts[role["kind"]]["worker_id"]
                == rows("send")[0]["role"]["worker"]
                for role in (turn["role"] for turn in turns)
            )
            and [(s["call"], s["role"]["attempt"]) for s in turns]
            == [(s["call"], s["attempt"]) for s in t["transport_turns"]],
            "Unmatched task or attempt",
        )
        require(
            t["request"]["goal"] == sim.QUESTION
            and t["request"]["options"].get("project_guide", 0) == spec.version,
            "Wrong profile",
        )
        require([r["fields"] for r in rows("draft")] == [None], "Expected optional fallback")
        start, end = (9893, 9939) if spec.version else (0, 1024)
        required = [3, 1, 1, 1] + ([1] if spec.version else [])
        required += [0] * (len(sends) - len(required))
        require(
            [s["balance"]["required"] for s in rows("send")] == required,
            "Reservation timing changed",
        )
        sources = rows("source_read")
        require(
            [(s["start"], s["end"], s["assigned"], s["file"], s["role"]["kind"]) for s in sources]
            == [(start, end, None, 0, "solve")],
            "Wrong discovery",
        )
        charged = rows("send")[required.index(0)]
        require(
            sources[0]["call"] == charged["call"] and sources[0]["role"] == charged["role"],
            "Discovery receipt mismatch",
        )
        balance = t["balance"]
        require(
            balance["initial_ceiling"] == balance["ceiling"] == 16
            and balance["recorded"] == balance["dispatched"] == len(sends)
            and balance["uncommitted"] == 16 - len(sends)
            and not any(
                balance[k]
                for k in (
                    "held",
                    "charged",
                    "committed",
                    "without_reply",
                    "cancelled",
                    "discrepancies",
                )
            ),
            "Unsettled charges",
        )
        summary.update(
            roles=[e["role"]["kind"] for e in rows("send")],
            required=required,
            discovery=[start, end],
            previews=[
                sum(len(x["text"].encode()) for x in sim.view(sends[i])[1]["samples"])
                for i in (0, 1, 7)
            ],
        )
        if spec.missing:
            require(sample == initial, "Negative preview changed")
    else:
        require(guide == spec.help and sample == initial, "Different opening access")
    return summary, sample


def offline():
    """Run all fake transports and freeze the exact expected message arrays."""
    initial = None
    paths = {}
    for spec in schedule():
        with patch.object(project, "GUIDE_VERSION", spec.version):
            if spec.client:
                case = measured.client(spec.commands, not spec.missing)
            else:
                server = measured.TestServer(spec.replies, True)
                with measured.metadata(server):
                    case = sim.direct(
                        spec.commands, spec.help, initial, True, measured=server, common_parser=True
                    )
        summary, initial = check(case, spec, initial)
        paths[spec.name] = dict(
            rows=[dict(messages=digest(s["messages"])) for s in case["sent"]],
            replies=spec.replies,
            summary={k: v for k, v in summary.items() if k != "ceilings"},
        )
    return paths


def manifest():
    """Pin all code that can affect the guide, observer or service."""
    result = probe.manifest()
    del result["messages"]
    root = Path(__file__).resolve().parents[2]
    files = [
        root / "plans/allocation/compact-access.md",
        root / "plans/allocation/checked-project-access.md",
        Path(__file__).with_name("direct.txt"),
        *sorted((root / "myrmia").rglob("*.py")),
        *sorted((root / "benchmarks/spending").glob("*.py")),
        root / "tests/test_compact_access.py",
    ]
    result["scripts"].update({str(p.relative_to(root)): probe.sha(p) for p in files})
    return dict(
        **result,
        order=[s.name for s in schedule()],
        paths=offline(),
        question=sim.QUESTION,
        source=digest(sim.LOG),
        seconds=600,
        simulated_replies=92,
        client_leases=68,
    )


class Observer(control.Observer):
    """Each scripted measurement for a send must match the guard."""

    failure = None
    index = 0
    cutoff = None

    def remaining_time(self):
        self.timeout = self.cutoff - time.monotonic()
        require(self.timeout > 0, "Role timeout")

    def fail(self, exc):
        if self.failure is None:
            self.failure = dict(error=type(exc).__name__, reason=str(exc), when=time.time())
            probe.save(self.folder / "failure.json", self.failure)

    @contextmanager
    def track(self):
        try:
            if self.failure:
                raise ValueError(self.failure["reason"])
            yield
        except BaseException as exc:
            self.fail(exc)
            raise

    def check(self):
        with self.track():
            super().check()
            if self.cutoff is not None:
                self.remaining_time()

    def metadata(self, *args, **kwargs):
        with self.track():
            return super().metadata(*args, **kwargs)

    def reject_post(self):
        with self.track():
            super().reject_post()

    def __call__(self, url, payload, headers=None, timeout=120):
        with self.track():
            require(timeout > 0 and not headers, "Invalid dispatch")
            require(self.cutoff is None, "Concurrent dispatch")
            self.cutoff = min(time.monotonic() + timeout, self.guard.deadline)
            # Recheck after the port, template, token and payload checks,
            # immediately before the simulator would consume a reply.
            self.before_send = self.remaining_time
            try:
                response = super().__call__(url, payload, headers, timeout)
                self.remaining_time()
            finally:
                self.cutoff = None
            calls = [len(item["request"]["tokens"]) for item in self.history]
            reserved = [n + 1 + 512 + 128 for n in calls]
            require(
                self.guard.admitted == set(range(len(calls)))
                and self.guard.receipts == [(n, 1) for n in calls]
                and [item["request"]["reserved"] for item in self.history] == reserved
                and self.guard.remaining == 65536 - sum(reserved)
                and self.guard.remaining >= 0
                and max(reserved) <= 4096,
                "Incorrect guard accounting",
            )
            return response

    def operation(self, kind, value):
        with self.track():
            self.index += 1
            probe.save(
                self.folder / f"direct-{self.index}.json",
                dict(role="direct", kind=kind, value=value, when=time.time(), turn=len(self.sent)),
            )

    @contextmanager
    def capture(self):
        with super().capture():
            try:
                with self.track():
                    yield
            except BaseException:
                try:
                    live.drain()
                except BaseException as cleanup:
                    probe.save(
                        self.folder / "cleanup.json",
                        dict(error=type(cleanup).__name__, reason=str(cleanup)),
                    )
                raise
            else:
                live.drain()

    def rpc(self, path, data=None):
        self.remaining_time()
        if path == "/v1/chat/completions":
            request = self.history[-1]["request"]
            pair = (digest(data["messages"]), digest([request["rendered"], request["tokens"]]))
            require(
                self.measurements and all(v == pair for v in self.measurements),
                "Caller rendering changed",
            )
        return super().rpc(path, data)


def batch(folder, frozen, deadline):
    initial = None
    results = {}
    leases = set()
    count = 0
    with probe.service(folder, deadline) as (rpc, log):
        control.validate_service(load(folder / "props.json"))
        pid = load(folder / "start.json")["pid"]
        for spec in schedule():
            live.drain()
            path = folder / spec.name
            path.mkdir()
            expected = frozen["paths"][spec.name]
            obs = Observer(spec.replies, path, expected["rows"], rpc, pid, deadline, spec.client)

            def observe_error(exc):
                if not (
                    spec.missing
                    and isinstance(exc, PromptError)
                    and "Required source ranges did not fit and were not retrieved" in str(exc)
                ):
                    obs.fail(exc)

            try:
                with patch.object(project, "GUIDE_VERSION", spec.version):
                    case = control.workflow(
                        obs,
                        spec.commands,
                        spec.help,
                        initial,
                        common_parser=True,
                        record=obs.operation,
                        on_error=observe_error,
                    )
                probe.save(path / "case.json", case)
                live.drain()
                obs.check()
                summary, initial = check(case, spec, initial)
                require(
                    {k: v for k, v in summary.items() if k != "ceilings"} == expected["summary"],
                    "Unfrozen outcome",
                )
                require(
                    len(obs.guard.receipts)
                    == len(obs.guard.admitted)
                    == len(obs.history)
                    == len(spec.replies)
                    and not obs.guard.stopped
                    and obs.pending is None
                    and not obs.measurements,
                    "Incomplete metering",
                )
                count += len(obs.history)
                if spec.client:
                    for e in case["trace"]["events"]:
                        if e["kind"] == "send":
                            lease = e["data"]["reservation"]
                            require(lease and lease not in leases, "Missing or reused lease")
                            leases.add(lease)
                results[spec.name] = dict(
                    summary=summary,
                    rendered=[r[0] for r in obs.guard.receipts],
                    reserved=65536 - obs.guard.remaining,
                    metadata=obs.calls,
                )
            except BaseException as exc:
                obs.fail(exc)
                raise
            finally:
                probe.save(path / "history.json", obs.history)
                probe.save(
                    path / "accounting.json",
                    dict(
                        first=obs.failure,
                        pending=obs.pending,
                        unused=obs.measurements,
                        admitted=sorted(obs.guard.admitted),
                        receipts=obs.guard.receipts,
                        remaining=obs.guard.remaining,
                    ),
                )
    text = log.read_text(errors="replace")
    require(
        count == 92
        and len(leases) == 68
        and len(results) == 12
        and "listening on" in text
        and "launch_slot" not in text
        and "release:" not in text
        and time.monotonic() < deadline,
        "Unexpected activity or incomplete batch",
    )
    live.drain()
    return dict(simulated_replies=count, forwarded_chats=0, leases=len(leases), paths=results)


def main(action, folder):
    folder = Path(folder)
    if action == "freeze":
        folder.mkdir(mode=0o700)
        probe.save(folder / "freeze.json", manifest())
        return
    require(action == "run", "Expected freeze or run")
    with (folder / "attempt").open("x"):
        try:
            with live.clock() as deadline:
                frozen = load(folder / "freeze.json")
                require(manifest() == frozen, "Changed freeze")
                result = batch(folder, frozen, deadline)
                probe.save(folder / "results.json", result)
        except BaseException as exc:
            probe.save(folder / "stop.json", dict(error=type(exc).__name__, reason=str(exc)))
            raise


if __name__ == "__main__":
    main(*sys.argv[1:])
