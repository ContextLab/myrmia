"""Two-stage observation of one independently authored project. No grading inputs."""

from contextlib import contextmanager
from copy import deepcopy
import json
import time
from unittest.mock import patch

from myrmia import admission, project, project_tokens, submission
from . import access_service as service, autonomous_access as live, checked_access as control
from . import probe_transport as probe, scripted_access as sim
from .checked_access import digest, load
from .paper_transport import require


CANCEL = "Independent opening observed without generation"
GUIDE = project.CompactGuide.HELP
CHAT = "/v1/chat/completions"
CAPS = dict(direct=1800, draft=1800, solve=4096, repair=4096, integrate=4096, verify=1024)


# System role hashes from the preceding compact-guide metadata study.
SYSTEM = {
    True: "310ff57f276f8cf642a1c84a45629637a9ff74adcf9ed4dfcc6f0ad490691ebe",
    False: "61ebc51e83ba455fc115fdce72490208c9bb7dcbc9b9be814e98c51af85732c7",
}


def opening(request, source, client):
    proposal = request["original"]
    guide, view = sim.view(proposal)
    system, user = proposal["messages"]
    body = source.question + ("\n\n" if client else "\n") + GUIDE + "\n" + project.compact(view)
    require(
        digest(system) == SYSTEM[client] and user == dict(role="user", content=body),
        "Unexpected opening messages",
    )
    raw = source.log.encode()
    [sample] = view["samples"]
    n = len(sample["text"].encode())
    require(
        guide == GUIDE
        and source.question in proposal["messages"][-1]["content"]
        and 0 < n < len(raw)
        and view
        == dict(
            count=1,
            files=[[0, "log.txt", len(raw), "text"]],
            next=None,
            samples=[dict(id=0, start=0, text=raw[:n].decode(), next=n)],
        ),
        "Different opening view",
    )
    return dict(
        question=digest(source.question),
        source=digest(source.log),
        guide=digest(guide),
        preview=digest(view),
        length=n,
        original=digest(proposal),
        effective=digest(request["wire"]),
        messages=digest(proposal["messages"]),
        template=digest(request["rendered"]),
        tokens=digest(request["tokens"]),
    )


class Observer(live.Live):
    """Keep the original caller path. Only the second stage permits a POST."""

    def __init__(self, client, folder, rpc, pid, deadline, log, source, expected=None):
        super().__init__("client" if client else "direct-full", folder, rpc, pid, deadline, log)
        self.source = source
        self.expected = expected
        self.signature = None
        self.proposals = []
        self.validated = []
        self.operations = 0
        self.cancelled = False
        self.cutoff = None
        self.active = None

    def fail(self, exc):
        if self.cancelled and isinstance(exc, admission.NotSent) and str(exc) == CANCEL:
            return
        if self.failure is None:
            super().fail(exc)
            probe.save(
                self.folder / "failure.json",
                dict(error=type(exc).__name__, reason=str(exc), when=time.time()),
            )

    def metadata(self, func, url, body, headers, timeout):
        index = self.calls + 1
        info = dict(url=url, started=time.time(), timeout=timeout)
        try:
            return super().metadata(func, url, body, headers, timeout)
        except BaseException as exc:
            info.update(error=type(exc).__name__, reason=str(exc))
            raise
        finally:
            probe.save(
                self.folder / f"metadata-{index}-{info['started']}.json",
                dict(info, finished=time.time()),
            )

    def drain(self):
        try:
            live.drain()
        except BaseException as exc:
            self.fail(exc)
            if isinstance(self.guard_rpc, service.Endpoint):
                self.guard_rpc.process.kill()
            import threading

            for thread in threading.enumerate():
                if thread.name == "myrmia-transport":
                    thread.join()
            raise

    def reject_post(self):
        try:
            super().reject_post()
        except BaseException as exc:
            self.fail(exc)
            raise

    def __call__(self, url, payload, headers=None, timeout=120):
        try:
            require(not self.cancelled and self.cutoff is None, "Unexpected dispatch")
            require(timeout > 0 and (self.client or timeout == 120), "Invalid timeout")
            self.cutoff = min(self.guard.deadline, time.monotonic() + timeout)
            number = len(self.proposals) + 1
            self.proposals.append(deepcopy(payload))
            probe.save(
                self.folder / f"proposal-{number}.json",
                dict(when=time.time(), timeout=timeout, payload=payload),
            )
            reply = super().__call__(url, payload, headers, timeout)
            probe.save(
                self.folder / f"receipt-{number}.json",
                dict(
                    when=time.time(),
                    usage=self.guard.receipts[-1],
                    remaining=self.guard.remaining,
                    admitted=sorted(self.guard.admitted),
                ),
            )
            self.validated.append(self.guard.receipts[-1])
            require(time.monotonic() < self.cutoff, "Response after dispatch cutoff")
            return reply
        except BaseException as exc:
            self.fail(exc)
            raise
        finally:
            self.cutoff = None

    def record(self, key, name, data):
        super().record(key, name, data)
        probe.save(self.folder / f"{name}-{key + 1}.json", dict(when=time.time(), value=data))

    def rpc(self, path, data=None):
        self.check()
        require(self.cutoff and time.monotonic() < self.cutoff, "Dispatch expired")
        if path != CHAT:
            require(path in ("/props", "/apply-template", "/tokenize"), "Unexpected guard query")
            return self.guard_rpc(path, data, cutoff=self.cutoff)
        item = self.history[-1]
        r = item["request"]
        count = len(r["tokens"])
        pair = digest(data["messages"]), digest([r["rendered"], r["tokens"]])
        require(
            not self.pending
            and self.measurements
            and self.measurements[-1] == pair
            and self.seen[pair[0]] == pair[1],
            "Caller and guard disagree",
        )
        item["measurements"] = list(self.measurements)
        self.measurements.clear()
        number = len(self.history)
        actor = dict(kind="direct")
        if self.client:
            send = service.dispatch(self.folder, self.history, self.timeout)
            item["intent"] = send
            actor = send["role"]
            require(
                actor["model"] == str(probe.MODEL)
                and actor["provider"] == "local"
                and send["project_size"] == vars(project_tokens.Size(4096, count)),
                "Wrong worker or sizing",
            )
        role = actor["kind"]
        proposed = r["original"]
        require(
            role in CAPS
            and proposed["max_tokens"] == min(CAPS[role], 4096 - count - 257)
            and proposed["temperature"] == (0 if role in ("direct", "draft") else 0.2)
            and data == dict(proposed, temperature=0, max_tokens=512, stream=False)
            and r["reserved"] == count + 641
            and self.guard.remaining == 65536 - sum(x["request"]["reserved"] for x in self.history),
            "Dispatch settings or budget changed",
        )
        self.active = actor
        if number == 1:
            require(role == ("draft" if self.client else "direct"), "Wrong opening role")
            require(proposed["max_tokens"] == 1800, "Opening allowance reduced")
            self.signature = opening(r, self.source, self.client)
            if self.expected is not None:
                require(self.signature == self.expected, "Opening changed before dispatch")
            probe.save(self.folder / "signature.json", self.signature)
        if self.expected is None:
            require(
                number == 1 and admission.before_post(self.cutoff - time.monotonic()) > 0,
                "Invalid opening cancellation",
            )
            self.cancelled = True
            probe.save(
                self.folder / "cancel.json", dict(reason=CANCEL, when=time.time(), role=actor)
            )
            require(time.monotonic() < self.cutoff, "Late opening cancellation")
            raise admission.NotSent(CANCEL)
        result = self.guard_rpc(path, data, cutoff=self.cutoff)
        self.sent.append(deepcopy(data))
        return result

    def operation(self, kind, value):
        self.operations += 1
        try:
            probe.save(
                self.folder / f"operation-{self.operations}.json",
                dict(
                    when=time.time(), role=self.active, turn=len(self.sent), kind=kind, value=value
                ),
            )
        except BaseException as exc:
            self.fail(exc)
            raise

    @contextmanager
    def capture(self):
        attach = submission.Submission.attach

        def observe(session, req, *args, **kwargs):
            value = attach(session, req, *args, **kwargs)
            original = req.meta.get("exchange")
            if original:

                def exchange(command):
                    self.operation("command", command)
                    try:
                        result = original(command)
                    except BaseException as exc:
                        self.fail(exc)
                        self.operation("exception", str(exc))
                        raise
                    self.operation("result", result)
                    return result

                req.meta["exchange"] = exchange
            return value

        with control.Observer.capture(self), patch.object(submission.Submission, "attach", observe):
            try:
                yield
            except BaseException as exc:
                self.fail(exc)
                try:
                    self.drain()
                except BaseException as cleanup:
                    probe.save(self.folder / "cleanup.json", dict(reason=str(cleanup)))
                raise
            else:
                self.drain()


def check_cancelled(obs, case):
    require(
        obs.cancelled
        and obs.signature
        and len(obs.history) == len(obs.proposals) == 1
        and obs.guard.admitted == {0}
        and not obs.failure
        and not obs.sent
        and not obs.guard.receipts
        and not obs.pending
        and not obs.measurements
        and obs.history[0]["stop"] == CANCEL
        and "response" not in obs.history[0],
        "Opening did not stop cleanly",
    )
    if not obs.client:
        require(case["result"] == dict(error=CANCEL) and not case["tools"], "Direct cancellation")
        return
    t = case["trace"]
    events = t["events"]
    [send] = [e["data"] for e in events if e["kind"] == "send"]
    [cancel] = [e["data"] for e in events if e["kind"] == "not_sent"]
    b = t["balance"]
    require(
        case["result"] == dict(error="ValueError", detail=CANCEL)
        and t["request"]["goal"] == obs.source.question
        and t["request"]["options"]["project_guide"] == 1
        and not t["run"]
        and send == obs.history[0]["intent"]
        and cancel == dict(call=send["call"], role=send["role"], planning=True)
        and not any(e["kind"] in (*submission.TERMINAL, "service", "workspace") for e in events)
        and [e["data"] for e in events if e["kind"] == "error"]
        == [dict(type="ValueError", message=CANCEL)]
        and [e["data"] for e in events if e["kind"] == "planning_call"]
        == [dict(number=1, limit=16)]
        and b["uncommitted"] == b["initial_ceiling"] == b["ceiling"] == 16
        and b["cancelled"] == 1
        and not any(
            b[k]
            for k in (
                "held",
                "recorded",
                "dispatched",
                "planning",
                "discrepancies",
                "without_reply",
            )
        )
        and not service.marker().read_bytes(),
        "Client cancellation",
    )


def rejection(reason, last):
    from myrmia.answer_checks import failure_problem

    if last["role"]["kind"] != "verify":
        from myrmia.decisions import parse

        try:
            parse(
                dict(content=last["content"]),
                last["finish"],
                dict(decisions=True, clarify=True),
                False,
            )
        except ValueError as exc:
            return str(exc) == reason
        return False
    error = failure_problem(last["content"])
    return bool(error and reason in (error, "verifier failed: " + error))


def run_case(obs, view):
    def failed(exc):
        probe.save(
            obs.folder / "caller-error.json",
            dict(error=type(exc).__name__, reason=str(exc), when=time.time()),
        )
        if obs.expected is None and not (obs.cancelled and str(exc) == CANCEL):
            obs.fail(exc)
        if not obs.client and obs.expected is not None:
            obs.fail(exc)

    try:
        case = control.workflow(
            obs,
            None,
            GUIDE,
            view,
            fixture=obs.source,
            common_parser=True,
            record=obs.operation,
            on_error=failed,
        )
        probe.save(obs.folder / "case.json", case)
        if obs.expected is None:
            check_cancelled(obs, case)
        else:
            live.verify(case, obs, fixture=obs.source, rejection=rejection)
            require(not obs.failure and not obs.cancelled, "Failed observation")
            if obs.client:
                t = case["trace"]
                require(
                    all(
                        e["data"]["identity"] == "match"
                        for e in t["events"]
                        if e["kind"] == "receive"
                    )
                    and [e["data"] for e in t["events"] if e["kind"] == "send"]
                    == [item["intent"] for item in obs.history]
                    and t["request"]["options"].get("project_guide") == 1
                    and not service.marker().read_bytes(),
                    "Profile, identity, intent or lease",
                )
                ops = [e["data"] for e in t["events"] if e["kind"] == "workspace"]
                require(obs.operations == len(ops) * 2, "Unmatched Client operations")
                for i, work in enumerate(ops):
                    start, end = [load(obs.folder / f"operation-{2 * i + j}.json") for j in (1, 2)]
                    require(
                        start["role"] == end["role"] == work["role"]
                        and start["value"] == work["command"]
                        and json.loads(end["value"]) == work["result"],
                        "Tool observation mismatch",
                    )
            else:
                require(obs.operations == len(case["tools"]) * 2, "Unmatched Direct operations")
        return case
    except BaseException as exc:
        obs.fail(exc)
        if obs.client and not (obs.folder / "case.json").exists():
            from contextlib import closing
            from myrmia.store import Store

            try:
                with closing(Store(obs.folder / "state", read_only=True)) as store:
                    [sub] = submission.listing(store)
                    probe.save(
                        obs.folder / "partial-trace.json", submission.load(store, sub["id"]).trace()
                    )
            except Exception as trace_error:
                probe.save(obs.folder / "trace-error.json", dict(reason=str(trace_error)))
        raise
    finally:
        probe.save(obs.folder / "history.json", obs.history)
        probe.save(
            obs.folder / "accounting.json",
            dict(
                failure=obs.failure,
                admitted=sorted(obs.guard.admitted),
                remaining=obs.guard.remaining,
                guard_receipts=obs.guard.receipts,
                receipts=obs.validated,
                pending=obs.pending,
                unused=obs.measurements,
                proposed=len(obs.proposals),
                responses=len(obs.sent),
                operations=obs.operations,
            ),
        )


def prepare(folder, client, rpc, log, deadline, source, expected=None):
    path = folder / ("client" if client else "direct")
    path.mkdir()
    control.validate_service(load(folder / "props.json"))
    pid = load(folder / "start.json")["pid"]
    return Observer(client, path, rpc, pid, deadline, log, source, expected)


def gate(folder, source, deadline):
    with probe.service(folder, deadline, transport=service.Endpoint) as (rpc, log):
        client = prepare(folder, True, rpc, log, deadline, source)
        run_case(client, None)
        view = sim.view(client.proposals[0])[1]
        direct = prepare(folder, False, rpc, log, deadline, source)
        run_case(direct, view)
        require(
            all(
                client.signature[k] == direct.signature[k]
                for k in ("question", "source", "guide", "preview", "length")
            ),
            "Opening mismatch",
        )
    live.drain()
    text = log.read_text(errors="replace")
    require(
        "listening on" in text
        and all(w not in text for w in ("launch_slot", "release:", CHAT))
        and all(load(p)["path"] != CHAT for p in folder.glob("wire-*.json")),
        "Unexpected inference",
    )
    return dict(client=client.signature, direct=direct.signature, preview=view, forwarded=0)
