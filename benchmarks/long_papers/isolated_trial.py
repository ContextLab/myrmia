"""A single synthetic document submitted to the dedicated service. No benchmark items."""

from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from threading import Lock
import json
import os
from pathlib import Path
import sys
import time
import traceback
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks import queued_trial as trial, short_observe, group_review, guided
from benchmarks.field_return import report
from myrmia import Client, PromptError, balances, documents, usage, local_ollama
from myrmia.workers import openai_compat as adapter
from . import followup, format_reader, isolated_service as service, observe, passage_trial
from .isolated_service import require

ROOT = Path(".benchmarks/isolated-worker").resolve()
ATTEMPT = ROOT / "attempt"
QUESTION = "How many large-print books did the Birch Street branch receive on October 14? Cite the report ID."


def packet():
    branches = (
        "River Road",
        "Linden Square",
        "Hill Park",
        "Green Street",
        "West End",
        "East Point",
        "Birch Street",
        "Railway Hill",
        "Cedar Lane",
        "High Plains",
        "Union Center",
        "Windsor Park",
    )
    reports = []
    for day in range(1, 29):
        for branch in branches:
            n = len(reports) + 1
            reports.append(
                f"[R{n:03}] October {day} at {branch}. The library received {13 + (n * 17) % 67} large-print books and {4 + (n * 11) % 23} audiobooks. Staff checked the shipment against the invoice and moved it to the sorting desk."
            )
    body = "\n\n".join(reports)
    [support] = [line for line in reports if "October 14 at Birch Street." in line]
    require(
        support.startswith(
            "[R163] October 14 at Birch Street. The library received 37 large-print books "
        )
        and len(body.encode()) > 48000,
        "Synthetic source changed",
    )
    return SimpleNamespace(prompt=QUESTION, text=body, support=support)


def digest(value):
    return trial.digest(json.dumps(value, sort_keys=True, ensure_ascii=False).encode())


class Observer:
    """Only observe requests to the owned listener. Never manufacture a result."""

    def __init__(self, server):
        self.server = server
        self._wire = []
        self._lock = Lock()
        self._closed = False
        self._checking = 0
        self.failed = False

    def _freeze(self):
        if self._closed:
            return
        self._closed = True
        if self._checking:
            self.failed = True
            self._wire.append(
                dict(
                    kind="metadata_failure",
                    error="Incomplete",
                    stage="caller",
                    outstanding=self._checking,
                )
            )
        for entry in self._wire:
            if "pending" in entry:
                entry.update(error="Incomplete", stage=entry.pop("pending"))
                self.failed = True

    def close(self):
        """Seal at the collector boundary, even if a transport thread outlives it."""
        with self._lock:
            self._freeze()
            return deepcopy(self._wire)

    def _metadata(self, active):
        def checked(*args, **kwargs):
            with self._lock:
                require(not self._closed and not self.failed, "Observation stopped")
                self._checking += 1
            try:
                result = active(*args, **kwargs)
            except BaseException as exc:
                with self._lock:
                    self._checking -= 1
                    if not self._closed:
                        # The GET may have completed just as its caller timed out,
                        # or the transport thread may not have started at all.
                        self._wire.append(
                            dict(
                                kind="metadata_failure",
                                error=type(exc).__name__,
                                cause=type(exc.__cause__).__name__ if exc.__cause__ else None,
                            )
                        )
                        self.failed = True
                        self._freeze()
                raise
            with self._lock:
                self._checking -= 1
                require(not self._closed and not self.failed, "Observation stopped")
            return result

        return checked

    def _advance(self, entry, stage, **fields):
        with self._lock:
            require(not self._closed and not self.failed, "Observation stopped")
            entry.update(fields)
            if stage is None:
                entry.pop("pending")
            else:
                entry["pending"] = stage

    def wrap(self, fn, kind):
        def observed(url, *args, **kwargs):
            entry = {"kind": kind, "url": url, "pending": "ownership"}
            with self._lock:
                require(not self._closed and not self.failed, "Observation stopped")
                self._wire.append(entry)
            try:
                self.server.owner()
                endpoint = self.server.endpoint
                require(not kwargs.get("headers"), "Unexpected credentials")
                if kind == "chat":
                    require(url == endpoint + "/chat/completions", "Unexpected chat endpoint")
                    payload = args[0]
                    require(
                        payload["model"] == trial.MODEL
                        and payload.get("reasoning_effort") == "none",
                        "Unexpected generation",
                    )
                    fields = dict(payload=digest(payload))
                else:
                    require(url == endpoint[:-3] + "/api/ps", "Unexpected metadata endpoint")
                    fields = {}
                self._advance(entry, "transport", **fields)
                result = fn(url, *args, **kwargs)
                self._advance(entry, "verification")
                if kind == "chat":
                    [choice] = result["choices"]
                    msg = choice["message"]
                    self._advance(
                        entry,
                        None,
                        model=result["model"],
                        reasoning=group_review.reasoning_summary(result),
                        usage=json.loads(json.dumps(result["usage"])),
                        finish=choice["finish_reason"],
                        content=digest(msg.get("content") or ""),
                        tools=digest(msg.get("tool_calls") or []),
                    )
                else:
                    service.verify_active(result["models"])
                    self._advance(entry, None, model=deepcopy(result["models"][0]))
                return result
            except BaseException as exc:
                with self._lock:
                    if not self._closed:
                        self.failed = True
                        entry.update(error=type(exc).__name__, stage=entry.pop("pending"))
                raise

        return observed

    @contextmanager
    def monitor(self):
        with (
            patch.object(local_ollama, "active", self._metadata(local_ollama.active)),
            patch.object(documents, "_get_json", self.wrap(documents._get_json, "input")),
            patch.object(adapter, "_get_json", self.wrap(adapter._get_json, "admission")),
            patch.object(adapter, "_post_json", self.wrap(adapter._post_json, "chat")),
        ):
            yield


def collect(server, source, *, shared_pool=False, documents=None, paragraph_labels=True):
    state = server.folder / "state"
    observer = Observer(server)
    with patch.dict(
        os.environ, {"HOME": str(server.client_home), "MYRMIA_OPENJEV": "off"}, clear=True
    ):
        with Client(state) as client:
            worker = client.add_worker(trial.MODEL, endpoint=server.endpoint, ollama=True)
            started = time.monotonic()
            answer = error = None
            try:
                with observer.monitor():
                    answer = client.ask(
                        source.prompt,
                        files={"paper.txt": source.text},
                        worker=worker,
                        sole_model=True,
                        paragraph_labels=paragraph_labels,
                        shared_pool=shared_pool,
                        documents=documents,
                    )
            except (ValueError, PromptError) as exc:
                error = type(exc).__name__
            finally:
                seconds = time.monotonic() - started
                trial.save(server.folder / "wire.json", observer.close())
            history = observe.read(client, source)
        with Client(state) as reopened:
            require(history == observe.read(reopened, source), "Reopened trace or files differ")
            trace = history[0]
            root = {}
            if trace["run"]:
                task = reopened._store.get_task(trace["run"]["root_task_id"])
                root = {
                    key: task[key]
                    for key in ("goal", "reply_name", "source_notes", "context_window")
                }
    trace, counts, delivered, drafts = history
    result = dict(
        trace=trace,
        root_evidence=root,
        usage=counts,
        delivered=delivered,
        drafts=drafts,
        returned=answer,
        error=error,
        seconds=seconds,
        calls=len(counts["calls"]),
        input=counts["input_tokens"],
        generated=counts["generated_tokens"],
        reasoning=short_observe.total(counts["calls"], "reasoning_tokens"),
        cached=short_observe.total(counts["calls"], "cached_input"),
        usd=counts["estimated_usd"],
    )
    trial.save(server.folder / "capture.json", result)
    require(not observer.failed, "Incomplete observation")
    return result


def verify_usage(counts, limit):
    prompt, generated, total = (
        counts[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens")
    )
    cached = (counts.get("prompt_tokens_details") or {}).get("cached_tokens")
    require(
        all(type(n) is int for n in (prompt, generated, total, limit))
        and prompt > 0
        and prompt + generated == total
        and 0 <= generated <= limit
        and prompt + limit <= 262144
        and (cached is None or type(cached) is int and 0 <= cached <= prompt),
        "Invalid token counts",
    )


def check_planning_stop(data):
    """A stopped submission has planning receipts but no run ledger or delivery."""
    trace = data["trace"]
    events = trace["events"]

    def rows(kind):
        return report.rows(events, kind)

    sent = rows("send")
    require(
        sent
        and trace["run"] is None
        and trace["run_id"] is None
        and trace["status"] == "stopped"
        and all(
            trace[k] == []
            for k in ("attempts", "tasks", "results", "run_events", "transport_turns", "pending")
        )
        and not rows("assignment")
        and not rows("draft")
        and trace["result_manifest"]["publication"] is None
        and not trace["result_manifest"]["candidates"]
        and data["returned"] is None
        and data["delivered"] == []
        and data["drafts"] == {}
        and data["root_evidence"] == {},
        "Expected only a stopped planning submission",
    )
    [selected] = rows("selected")
    role = sent[-1]["role"]
    ledger = trace["balance"]
    require(
        selected["est_cost_per_call"] == 0
        and ledger["planning"] == len(sent)
        and not ledger["cancelled"]
        and ledger["uncommitted"] == 16 - len(sent)
        and role["kind"] == "draft"
        and not role.get("attempt")
        and not role.get("task")
        and all(
            s["role"] == role and s["provider"] == "local" and not s.get("paragraph_labels")
            for s in sent
        )
        and rows("planning_call") == [dict(number=i + 1, limit=16) for i in range(len(sent))]
        and all(c["estimated_usd"] == 0 for c in data["usage"]["calls"]),
        "Unverified planning balance",
    )
    require(
        data["error"] == "ValueError"
        and rows("error")
        == [
            dict(
                type="ValueError",
                message="No planning calls left after reserving execution and review",
            )
        ]
        and rows("planning_stop")
        == [dict(call=sent[-1]["call"], role=role, reason="no follow-up draft call")]
        and [e["kind"] for e in events[-4:]] == ["receive", "planning_stop", "clock", "error"]
        and events[-4]["data"]["call"] == sent[-1]["call"]
        and events[-4]["data"]["finish"] == "stop"
        and (events[-4]["data"]["content"] or "").strip().startswith("MYRMIA {"),
        "Unexpected planning error",
    )


def audit(data, wire, endpoint, source, *, paragraph_labels=True):
    trace = data["trace"]
    events = trace["events"]

    def rows(name):
        return report.rows(events, name)

    request = trace["request"]
    options = request["options"]
    require(
        request["goal"] == source.prompt
        and request["origin"] == "ask"
        and options["plan"]
        and options["sole_model"]
        and options.get("paragraph_labels", False) is paragraph_labels
        and options["max_calls"] == 16
        and options["deadline"] == "10m",
        "Request changed",
    )
    require(
        not trace["prior"]
        and not rows("response")
        and not rows("openjev")
        and rows("bypass") == [dict(helper="OpenJev", reason="sole_model")],
        "Unexpected intervention",
    )
    [file] = trace["files"]
    require(
        file["path"] == "paper.txt" and file["sha256"] == trial.digest(source.text.encode()),
        "Wrong attachment",
    )
    [selected] = rows("selected")
    local_ollama.validate(dict(selected, kind=selected["adapter"]))
    require(selected["ollama"] is True, "No dedicated service marker")
    require(
        selected["worker"] == options["worker"]
        and selected["model"] == trial.MODEL
        and selected["endpoint"] == endpoint
        and not selected["provider"]
        and not selected["allow_cloud"]
        and selected["reasoning"] == "auto"
        and selected["sole_model"],
        "Service changed",
    )
    require(
        rows("window") and all(w == dict(source="Ollama", window=262144) for w in rows("window")),
        "Fallback context",
    )
    require(not rows("not_sent"), "Cancelled transport requires inspection")
    sent = rows("send")
    ledger = trace["balance"]
    require(
        ledger == balances.reconcile(trace)
        and ledger["dispatched"] == len(sent) == data["calls"]
        and 0 < len(sent) <= ledger["ceiling"] == 16
        and not any(ledger[k] for k in ("discrepancies", "without_reply", "held")),
        "Unsettled calls",
    )
    if trace["run"] is None:
        check_planning_stop(data)
        status = "planning_stop"
    else:
        require(
            not any(ledger[k] for k in ("charged", "committed", "unpriced_attempts")),
            "Unsettled calls",
        )
        status = trace["run"]["status"]
        require(status in ("completed", "failed", "halted", "needs_test"), "No settled run")
    require(
        data["usage"] == usage.summarize(events)
        and data["input"] == data["usage"]["input_tokens"]
        and data["generated"] == data["usage"]["generated_tokens"]
        and data["usage"]["service_samples"] == data["calls"]
        and all(not turn["price"] for turn in trace["transport_turns"])
        and data["usd"] == data["usage"]["estimated_usd"] == 0,
        "Invalid costs",
    )
    require(len({s["call"] for s in sent}) == len(sent), "Duplicate call")
    require(any(e["kind"] == "input" for e in wire), "No observed context probe")
    calls = []
    for i, event in enumerate(wire):
        require("error" not in event and "pending" not in event, "Failed transport")
        require("model" in event, "Incomplete service observation")
        if event["kind"] == "chat":
            require(
                i > 0
                and wire[i - 1]["kind"] == "admission"
                and event["url"] == endpoint + "/chat/completions",
                "Unverified chat destination",
            )
            calls.append(event)
        else:
            require(event["kind"] in ("admission", "input"), "Unexpected metadata")
            require(event["url"] == endpoint[:-3] + "/api/ps", "Unverified metadata destination")
            service.verify_active([event["model"]])
    labels = 0
    for tx, rx, actual, charge in zip(
        sent, rows("receive"), calls, data["usage"]["calls"], strict=True
    ):
        payload = tx["payload"]
        require(
            tx["call"] == rx["call"] == charge["call"]
            and tx["role"] == rx["role"]
            and tx["role"]["worker"] == selected["worker"]
            and payload["model"] == rx["model"] == actual["model"] == trial.MODEL
            and rx["identity"] == "match",
            "Call identity",
        )
        require(
            payload["reasoning_effort"] == "none"
            and digest(payload) == actual["payload"]
            and actual["usage"] == rx["usage"]
            and digest(rx["content"] or "") == actual["content"]
            and digest(rx["tools"] or []) == actual["tools"]
            and rx["finish"] == actual["finish"],
            "Receipt mismatch",
        )
        require(
            actual["usage"]["prompt_tokens"] == charge["input_tokens"]
            and actual["usage"]["completion_tokens"] == charge["generated_tokens"],
            "Usage mismatch",
        )
        verify_usage(actual["usage"], payload["max_tokens"])
        group_review.check_signal(actual["reasoning"], "none")
        require(not rx["separate_reasoning"], "Reasoning setting mismatch")
        if info := tx.get("paragraph_labels"):
            require(
                tx["role"].get("task") == trace["run"]["root_task_id"]
                and tx["role"]["kind"] in ("solve", "integrate", "verify", "repair"),
                "Unexpected label role",
            )
            _, entries = passage_trial.original(payload, info, data["root_evidence"], source.text)
            require(bool(entries) == info["included"], "Incorrect label count")
            labels += bool(entries)
    if data["error"] is None:
        require(
            data["returned"] is not None
            and [data["returned"]] == data["delivered"]
            and status == "completed",
            "Caller delivery mismatch",
        )
    else:
        require(
            data["returned"] is None and not data["delivered"] and status != "completed",
            "Conflicting caller result",
        )
    return dict(
        calls=len(sent),
        roles=dict(Counter(s["role"]["kind"] for s in sent)),
        labels=labels,
        labels_omitted=dict(
            Counter(
                e["paragraph_labels"]["reason"]
                for e in sent
                if e.get("paragraph_labels") and not e["paragraph_labels"]["included"]
            )
        ),
        metadata=len(wire) - len(sent),
        input=data["input"],
        generated=data["generated"],
        seconds=round(data["seconds"], 3),
        remaining=ledger["uncommitted"],
        status=status,
        caller_error=data["error"],
        delivered=len(data["delivered"]),
    )


def run():
    require(not trial.command("git", "status", "--porcelain"), "Use a clean checkout")
    source = packet()
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not ATTEMPT.exists(), "The live attempt already exists")
    service.headroom(service.resources(ROOT), loading=True)
    ATTEMPT.mkdir(mode=0o700)
    try:
        execute(source)
    except BaseException as exc:
        trial.save(
            ATTEMPT / "failure.json",
            dict(
                error=type(exc).__name__,
                location=[
                    f"{Path(frame.filename).name}:{frame.name}:{frame.lineno}"
                    for frame in traceback.extract_tb(exc.__traceback__)[-4:]
                ],
                last_files=sorted(p.name for p in ATTEMPT.glob("*.json")),
            ),
        )
        raise


def execute(source):
    trial.save(
        ATTEMPT / "input.json",
        dict(commit=trial.command("git", "rev-parse", "HEAD"), **vars(source)),
    )
    with service.isolated(ATTEMPT) as server:
        cold = server.snapshot(loaded=False)
        trial.save(ATTEMPT / "cold.json", dict(endpoint=server.endpoint, **cold))
        service.headroom(cold["resources"], loading=True)
        trial.save(ATTEMPT / "preload.json", dict(start=time.time()))
        started = time.monotonic()
        result = server.control("generate", dict(model=trial.MODEL, stream=False))
        require(
            result["done"] and result["model"] == trial.MODEL and not result.get("response"),
            "Unexpected preload",
        )
        trial.save(
            ATTEMPT / "before.json",
            dict(preload_seconds=time.monotonic() - started, **server.snapshot(loaded=True)),
        )
        try:
            data = collect(server, source)
        finally:
            trial.save(ATTEMPT / "after.json", server.snapshot(loaded=True))
    trial.save(ATTEMPT / "closed.json", dict(clean=True))
    summary = audit(data, load("wire"), server.endpoint, source)
    trial.save(ATTEMPT / "summary.json", summary)
    print(json.dumps(summary, indent=2))


def load(stem):
    return json.loads((ATTEMPT / (stem + ".json")).read_bytes())


def render(data, source):
    """Use the common reader without QASPER conditions or grading claims."""
    record = dict(
        arm="A",
        source=dict(prompt=source.prompt, inputs={"paper.txt": source.text}),
        data=followup.prepare(data, source),
    )
    records = {"0-A": record}
    page = guided.focus_on_open(format_reader.render(records))
    head, sep, code = page.rpartition("const titleOf = (key) =>")
    require(sep and "function messages" in code, "Reader template changed")
    code = code[code.index("function messages") :]
    start = code.index('  field(\n    totals,\n    "Evaluation"')
    end = code.index("\n}", start)
    code = code[:start] + code[end:]
    code = code.replace("Recorded costs and scoring", "Recorded time and usage")
    code = code.replace(
        "Private · QASPER training · Observed calls in order. A saved draft is not a delivered answer.",
        "Private · Synthetic library reports · Observed model calls in order.",
    )
    code = code.replace(
        "Benchmark request with its required answer format. The recorded run used no operator assistance. Grading took place afterwards.",
        "Synthetic document request. No operator assistance or benchmark grading.",
    )
    code = code.replace(
        'const switcher = box(panel, "Same question", "intro");', "const switcher = panel;"
    )
    page = head + sep + ' "Library desk reports · Dedicated Qwen";\n' + code
    require(report.record(page) == records, "Reader data changed")
    return page


def replay():
    source = packet()
    request = load("input")
    require(all(request[k] == v for k, v in vars(source).items()), "Source changed")
    cold = load("cold")
    require(load("closed") == dict(clean=True) and cold["active"] == [], "Incomplete lifecycle")
    service.headroom(cold["resources"], loading=True)
    for info in (cold, load("before"), load("after")):
        require(
            info["version"] == {"version": service.VERSION}
            and info["installed"]["digest"] == trial.DIGEST,
            "Service changed",
        )
        service.headroom(info["resources"])
        if info is not cold:
            service.verify_active(info["active"])
    data = load("capture")
    summary = audit(data, load("wire"), cold["endpoint"], source)
    require(load("summary") == summary, "Summary changed")
    page = render(data, source)
    (ATTEMPT / "walkthrough.html").write_text(page)
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    os.umask(0o077)
    if not __debug__:
        raise RuntimeError("Enable verification")
    if sys.argv[1:] == ["run"]:
        run()
    elif sys.argv[1:] == ["replay"]:
        replay()
    else:
        raise SystemExit("Use run for one live observation or replay for a saved run")
