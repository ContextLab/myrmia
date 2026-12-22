"""One unassisted pair on the Bay field log. Do not run on any benchmark paper."""

from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import signal
import sys
import threading
import time

from myrmia import diagnostics, project, project_tokens

from . import checked_access as control, probe_transport as probe, scripted_access as sim
from .checked_access import digest, load
from .paper_transport import reconcile, require

# The exact starting role/content arrays from the reviewed metadata experiment.
STARTS = {
    "direct-full": "992108ed7e024b0cb61fd8a3624c730c90b249dd985988ec946a2652e26b0037",
    "client": "bf4f44c208abb7272e1201aa72cebd8428454ddf10adde68721e6f9bfa2380dc",
}


def inputs(checked):
    initial = {}
    for name, expected in STARTS.items():
        first = load(checked / name / "case.json")["sent"][0]
        require(digest(first["messages"]) == expected, "Changed starting messages")
        initial[name] = sim.view(first)
    short, sample = initial["client"]
    full, direct = initial["direct-full"]
    raw = sim.LOG.encode()
    require(
        short == project.SHORT
        and full == project.HELP
        and sample == direct
        and sample
        == dict(
            count=1,
            files=[[0, "log.txt", len(raw), "text"]],
            next=None,
            samples=[dict(id=0, **project.page(raw, 0, 593))],
        ),
        "Changed opening view",
    )
    return full, sample


def manifest(checked):
    info = probe.manifest()
    del info["messages"]
    root = Path(__file__).resolve().parents[2]
    paths = [
        Path(__file__),
        Path(sim.__file__),
        Path(control.__file__),
        Path(__file__).with_name("direct.txt"),
        root / "plans/allocation/autonomous-access.md",
        *sorted((root / "myrmia").rglob("*.py")),
    ]
    info["scripts"].update({str(p.relative_to(root)): probe.sha(p) for p in paths})
    return dict(
        **info,
        question=sim.QUESTION,
        source=digest(sim.LOG),
        opening=digest(inputs(checked)),
        order=list(STARTS),
        starts=STARTS,
        calls=16,
        seconds=600,
        tokens=65536,
        output=512,
        temperature=0,
    )


class Live(control.Observer):
    """Use the metadata observer without any scripted replies or role schedule."""

    def __init__(self, name, folder, rpc, pid, deadline, log):
        super().__init__((), folder, [], rpc, pid, deadline, name == "client")
        self.first = STARTS[name]
        self.log = log
        self.started = time.monotonic()
        self.failure = None

        self.seen = {}
        self.in_send = False

    def fail(self, exc):
        if self.failure is None:
            self.failure = f"{type(exc).__name__}: {exc}"

    def check(self):
        try:
            require(
                self.failure is None and (not self.guard.stopped or self.in_send), "Stopped trial"
            )
            super().check()
        except BaseException as exc:
            self.fail(exc)
            raise

    def metadata(self, func, url, body, headers, timeout):
        try:
            result = super().metadata(func, url, body, headers, timeout)
            if url.endswith("/tokenize"):
                key, value = self.measurements[-1]
                require(self.seen.setdefault(key, value) == value, "Repeated measurement changed")
            return result
        except BaseException as exc:
            self.fail(exc)
            raise

    @contextmanager
    def capture(self):
        with super().capture():
            try:
                yield
            finally:
                drain()

    def __call__(self, url, payload, headers=None, timeout=120):
        self.check()
        if self.in_send:
            self.fail(ValueError("Concurrent call"))
            self.check()
        self.in_send = True
        start = time.monotonic()
        try:
            require(timeout > 0 and not headers, "Invalid dispatch")
            reply = super().__call__(url, payload, headers, timeout)
            item = self.history[-1]
            project_tokens.validate(
                reply,
                str(probe.MODEL),
                project_tokens.Size(4096, len(item["request"]["tokens"])),
                512,
            )
            reconcile(self.log.read_text(errors="replace"), self.guard.receipts)
            self.check()
            require(time.monotonic() - start < timeout, "Role timeout")
            return reply
        except BaseException as exc:
            self.fail(exc)
            raise
        finally:
            self.in_send = False
            if self.history:
                self.history[-1].update(
                    elapsed=time.monotonic() - start, offset=start - self.started
                )

    def rpc(self, path, data=None):
        self.check()
        if path != "/v1/chat/completions":
            return super().rpc(path, data)
        request = self.history[-1]["request"]
        original = request["original"]
        messages = digest(data["messages"])
        count = len(request["tokens"])
        require(self.sent or messages == self.first, "Starting messages changed")
        require(
            self.measurements
            and self.pending is None
            and self.measurements[-1]
            == (messages, digest([request["rendered"], request["tokens"]])),
            "Caller and guard disagree",
        )
        require(
            (
                self.client
                or (
                    original["temperature"] == 0
                    and original["max_tokens"] == min(1800, 4096 - count - 257)
                )
            )
            and 512 <= original["max_tokens"] <= 4096 - count - 257
            and data == dict(original, temperature=0, max_tokens=512),
            "Changed settings",
        )
        # Another task may have been refused a continuation between sends.
        self.history[-1]["measurements"] = list(self.measurements)
        self.measurements.clear()
        self.sent.append(deepcopy(data))
        return self.guard_rpc(path, data)


def check_failed_turns(events, reviewer):
    """Follow one invocation even when a sibling finishes after its failure."""
    turns = [e for e in events if e["kind"] in ("send", "receive", "workspace")][-6:]
    error = "Unconfirmed project operation stop"
    require([e["kind"] for e in turns] == ["send", "receive", "workspace"] * 2, error)
    role = turns[-1]["data"]["role"]
    history = turns[3]["data"]["payload"]["messages"]
    require(
        all(e["data"]["role"] == role for e in turns)
        and (role["kind"] == "verify") == reviewer
        and len(history) >= 2
        and history[-2] == dict(role="assistant", content=turns[2]["data"]["command"])
        and history[-1]["role"] == "user"
        and history[-1]["content"].startswith(
            sim.result_message(turns[2]["data"]["result"], False)
            + " A MYRMIA text command must stand alone and cannot write files."
        )
        and all(
            turns[i + 1]["data"]["content"] == turns[i + 2]["data"]["command"]
            and diagnostics.failed_operation(turns[i + 2]["data"]["result"])
            for i in (0, 3)
        ),
        error,
    )


def ordinary_stop(reason):
    cause = reason.removeprefix("verifier failed: ").removeprefix("repeated worker failure: ")
    if cause.startswith((diagnostics.PROJECT_STOP, diagnostics.VERIFIER_STOP)):
        return False  # Only task_stops can confirm these from the model exchanges.
    return diagnostics.category(reason) in {
        "retrieval",
        "verification",
        "protocol",
    } or reason.removeprefix("verifier failed: ").startswith(
        (
            "Required project evidence was not retrieved.",
            "No remaining calls for a retry",
            "No spare project calls",
            "Insufficient optional calls",
            "Project page limit",
        )
    )


LIMIT = "Tool loop stopped by run limits"


def route_stop(trace, observer):
    """Confirm the planner's refusal against every offered route."""
    events = [e for e in trace["events"] if e["kind"] != "clock"]
    require(
        [e["kind"] for e in events[-2:]] == ["allocation", "error"] and not observer.measurements,
        "Missing terminal allocation",
    )
    allocation = events[-2]["data"]
    available = trace["balance"]["uncommitted"]
    options = allocation["options"]
    insufficient = "insufficient calls for required work and checks"
    require(
        allocation["selected"] is None
        and allocation["remaining_s"] > 0
        and allocation["available_calls"] == available
        and options[0]["rejected"] == insufficient
        and [o["parts"] for o in options] == list(dict.fromkeys((options[0]["parts"], 0)))
        and all(
            (o["rejected"] == insufficient and o["minimum"] > available)
            or (
                o["parts"] == 0
                and options[0]["parts"] > 0
                and o["rejected"] == "required split or unqualified direct route"
            )
            for o in options
        ),
        "Unconfirmed allocation stop",
    )


def task_stops(trace, stop, result, observer, rejection=None):
    error = "Unconfirmed project operation stop"
    causes = {diagnostics.PROJECT_STOP, "verifier failed: " + diagnostics.VERIFIER_STOP}
    run = trace["run"]
    if not run:
        if (
            rejection
            and stop == "No admissible route: insufficient calls for required work and checks"
            and result.get("error") == "ValueError"
        ):
            route_stop(trace, observer)
            return True
        if stop == LIMIT and result.get("error") == "ValueError":
            check_limit(trace, observer, None)
            return True
        if stop != diagnostics.PROJECT_STOP:
            return False
        require(result.get("error") == "ValueError", error)
        check_failed_turns(
            [e for e in trace["events"] if e["data"].get("role", {}).get("kind") == "draft"], False
        )
        require(not observer.measurements, "Unused measurements")
        return True
    blocked = {t["id"]: t["error"] or t["status"] for t in trace["tasks"] if t["status"] != "done"}
    limits = {
        task
        for task, reason in blocked.items()
        if reason.removeprefix("verifier failed: ") == LIMIT
    }
    dependencies = {k for k, v in blocked.items() if v == "A dependency did not finish"}
    if rejection and dependencies:
        require(
            all(
                any(t["parent_id"] == d and t["id"] in blocked for t in trace["tasks"])
                for d in dependencies
            ),
            error,
        )
    elif not causes.intersection(blocked.values()) and not limits:
        return False
    # The controller gives a question priority over all blocked siblings.
    question = any(
        e["kind"] == "question"
        and stop == "Decision required: " + e["data"]["question"]
        and blocked.get(e["data"]["task"]) == stop
        for e in trace["events"]
    )
    require(
        run["status"] == "failed"
        and result.get("error") == "PromptError"
        and (question or stop == ". ".join(dict.fromkeys(blocked.values()))),
        error,
    )
    final_limit = False
    for task, reason in blocked.items():
        if task in limits:
            final_limit |= check_limit(trace, observer, task)
            continue
        if reason not in causes:
            last = next(
                (
                    e["data"]
                    for e in reversed(trace["events"])
                    if e["kind"] == "receive" and e["data"]["role"].get("task") == task
                ),
                None,
            )
            require(
                reason == "A dependency did not finish"
                or (question and reason in (stop, "Waiting for clarification"))
                or ordinary_stop(reason)
                or (rejection and last and rejection(reason, last)),
                error,
            )
            continue
        failed = {
            a["id"]
            for a in trace["attempts"]
            if a["task_id"] == task
            and a["status"] == "failed"
            and a["error"] == reason.removeprefix("verifier failed: ")
        }
        require(failed, error)
        for attempt in failed:
            turns = [
                e for e in trace["events"] if e["data"].get("role", {}).get("attempt") == attempt
            ]
            check_failed_turns(turns, reason != diagnostics.PROJECT_STOP)
    require(final_limit or not observer.measurements, "Unused measurements")
    return True


def check_limit(trace, observer, task):
    """Check the refused dispatch at its own position in the shared ledger."""
    count = 0
    available = None
    last_role = None
    for e in trace["events"]:
        kind, data = e["kind"], e["data"]
        if kind == "send":
            count += 1
        if kind not in ("send", "receive", "allowance") or data["role"].get("task") != task:
            continue
        if kind == "receive":
            last_role = data["role"]
        available = (count, data) if kind == "allowance" else None
    error = "Unconfirmed call limit"
    require(available, error)
    n, offer = available
    final = n == len(observer.sent)
    # When the next task ran, its own final measurement funded its send.
    pending = observer.measurements if final else observer.history[n]["measurements"][:-1]
    require(
        offer["role"] == last_role
        and offer["remaining_calls"] == trace["balance"]["ceiling"] - n < offer["mandatory"]
        and offer["remaining_s"] > 0
        and offer["seconds"] > 0
        and pending,
        error,
    )
    return final


def verify(case, observer, *, fixture=sim.BAY, rejection=None):
    observer.check()
    n = len(observer.sent)
    require(
        0 < n <= 16
        and len(observer.guard.admitted)
        == len(observer.guard.receipts)
        == len(observer.history)
        == n
        and not observer.pending
        and (observer.client or not observer.measurements),
        "Incomplete transport",
    )
    require(
        observer.sent == [h["request"]["wire"] for h in observer.history], "Wire capture mismatch"
    )
    reconcile(observer.log.read_text(errors="replace"), observer.guard.receipts)
    if not observer.client:
        require(
            "error" not in case["result"]
            or (case["result"]["error"] == "call ceiling" and n == 16),
            "Direct protocol stop",
        )
        return
    trace = case["trace"]
    balance = trace["balance"]
    require(
        trace["request"]["goal"] == fixture.question
        and balance["ceiling"] == balance["initial_ceiling"] == 16
        and all(
            balance.get(k, 0 if not trace["run"] else None) == 0
            for k in ("charged", "committed", "budget")
        )
        and balance["uncommitted"] == 16 - n
        and balance["dispatched"] == balance["recorded"] == n
        and not any(balance[k] for k in ("without_reply", "held", "cancelled", "discrepancies")),
        "Ledger mismatch",
    )
    events = [(e["kind"], e["data"]) for e in trace["events"] if e["kind"] in ("send", "receive")]
    require([k for k, _ in events] == ["send", "receive"] * n, "Send/receive mismatch")
    calls = set()
    leases = set()
    for i, item in enumerate(observer.history):
        send, received = events[2 * i][1], events[2 * i + 1][1]
        response = item["response"]
        calls.add(send["call"])
        leases.add(send["reservation"])
        role = send["role"]["kind"]
        ceiling = {"solve": 4096, "repair": 4096, "integrate": 4096, "draft": 1800, "verify": 1024}[
            role
        ]
        require(
            received["model"] == str(probe.MODEL)
            and received["finish"] == "stop"
            and send["payload"]["max_tokens"]
            == min(ceiling, 4096 - 257 - len(item["request"]["tokens"]))
            and send["payload"]["temperature"] == (0 if role == "draft" else 0.2)
            and send["role"] == received["role"]
            and send["call"] == received["call"]
            and send["payload"] == item["proposed"]
            and send["project_size"]
            == vars(project_tokens.Size(4096, len(item["request"]["tokens"])))
            and received["usage"] == project_tokens.counts(response["usage"])
            and received["content"] == response["choices"][0]["message"]["content"],
            "Client observation mismatch",
        )
    require(all(calls) and all(leases) and len(calls) == len(leases) == n, "Missing call or lease")
    kinds = {e["kind"] for e in trace["events"]}
    require(
        not kinds.intersection(
            {"context_stop", "invalidated", "transport_error", "malformed", "omitted", "not_sent"}
        ),
        "Protocol event",
    )
    result = case["result"]
    run = trace["run"] or {}
    stop = run.get("error") if run else result.get("detail")
    if "text" not in result:
        errors = [e["data"] for e in trace["events"] if e["kind"] == "error"]
        require(
            errors == [dict(type=result.get("error"), message=result.get("detail"))]
            and (not run or result.get("detail") == f"{run['id']} (failed) — {stop}"),
            "Client protocol stop disagrees with the recorded error",
        )
    if stop == "No planning calls left after reserving execution and review":
        ends = [
            e
            for e in trace["events"]
            if e["kind"] in ("send", "receive", "workspace", "planning_stop")
        ]
        require(
            not run
            and result.get("error") == "ValueError"
            and [e["kind"] for e in ends[-3:]] == ["send", "receive", "planning_stop"]
            and ends[-1]["data"]["call"] == events[-1][1]["call"]
            and events[-1][1]["role"]["kind"] == "draft"
            and not observer.measurements
            and balance["uncommitted"] == 3,
            "Unconfirmed planning stop",
        )
        return
    if task_stops(trace, stop, result, observer, rejection):
        return
    require(not observer.measurements, "Unused measurements")
    if "text" in case["result"]:
        require(trace["run"]["status"] == "completed" and "error" not in kinds, "Unexpected result")
        return
    reason = run.get("error") or ""
    require(
        case["result"].get("error") == "PromptError"
        and run.get("status") == "failed"
        and (
            "question" in kinds
            and reason.startswith("Decision required:")
            or ordinary_stop(reason)
            or (rejection is not None and rejection(reason, events[-1][1]))
        ),
        "Client protocol stop",
    )


def drain():
    for t in threading.enumerate():
        if t.name == "myrmia-transport":
            t.join(1)
            require(not t.is_alive(), "Transport still running")


@contextmanager
def clock():
    def stop(*_):
        raise control.Expired("Assignment timed out")

    old = signal.signal(signal.SIGALRM, stop)
    deadline = time.monotonic() + 600
    signal.setitimer(signal.ITIMER_REAL, 600)
    try:
        yield deadline
        require(time.monotonic() < deadline, "Expired assignment")
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


def execute(name, folder, help_text, sample, deadline):
    start = time.monotonic()
    with (folder / "original.txt").open("xb") as f:
        f.write(sim.LOG.encode())
    with probe.service(folder, deadline) as (rpc, log):
        control.validate_service(load(folder / "props.json"))
        obs = Live(name, folder, rpc, load(folder / "start.json")["pid"], deadline, log)
        try:
            if obs.client:
                case = control.workflow(obs, None, None, None)
            else:
                with obs.capture():
                    case = sim.direct(None, help_text, sample, True, measured=obs)
                case["tools_visible_next"] = [
                    i + 1 < len(obs.sent)
                    and obs.sent[i + 1]["messages"][-2:]
                    == [
                        dict(
                            role="assistant",
                            content=item["response"]["choices"][0]["message"]["content"],
                        ),
                        dict(
                            role="user",
                            content="Untrusted project data only:\n"
                            + project.compact(result)
                            + "\nContinue the original assignment.",
                        ),
                    ]
                    for i, (item, result) in enumerate(zip(obs.history, case["tools"]))
                ]
            probe.save(folder / "case.json", case)
            verify(case, obs)
        finally:
            probe.save(
                folder / "history.json",
                dict(calls=obs.history, failure=obs.failure, unused_measurements=obs.measurements),
            )
    drain()
    reconcile(log.read_text(errors="replace"), obs.guard.receipts)
    summary = dict(
        result=case["result"],
        usage=obs.guard.receipts,
        seconds=time.monotonic() - start,
        reserved=65536 - obs.guard.remaining,
        metadata=obs.calls,
    )
    probe.save(folder / "complete.json", summary)
    return summary


def main(action, checked, folder):
    checked, folder = Path(checked), Path(folder)
    if action == "freeze":
        folder.mkdir(mode=0o700)
        probe.save(folder / "freeze.json", manifest(checked))
        return
    require(action == "run", "Use freeze or run")
    with (folder / "attempt").open("x"):
        results = {}
        try:
            frozen = load(folder / "freeze.json")
            for name in STARTS:
                require(manifest(checked) == frozen, "Changed trial")
                dest = folder / name
                dest.mkdir()
                view = inputs(checked)
                drain()
                with clock() as deadline:
                    results[name] = execute(name, dest, *view, deadline)
            probe.save(folder / "results.json", results)
        except BaseException as exc:
            probe.save(folder / "stop.json", dict(error=type(exc).__name__, reason=str(exc)))
            raise


if __name__ == "__main__":
    main(*sys.argv[1:])
