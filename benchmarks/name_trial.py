"""Single-use, local-only filename role study. See plans/allocation/names-by-role.md."""

from contextlib import contextmanager, nullcontext
import json
import os
from pathlib import Path
import re
import signal
import sys
import time

from myrmia import ollama_review
from . import group_review as service, intent, name_roles as roles, queued_trial as trial
from . import reconcile_results
from .spending.checked_access import load
from .spending.paper_transport import require


def registration():
    """Read only the four public development sets. No service access."""
    head = trial.command("git", "rev-parse", "HEAD")
    intent.clean(head)
    rows = list(roles.examples())
    calls = dict(roles.schedule(rows))
    require(
        len(rows) == 95
        and len(calls) == 188
        and list(calls)[:2] == ["smoke-A", "smoke-B"]
        and [r["id"] for r in rows if not roles.choices(r)] == ["dev32"],
        "Schedule changed",
    )
    for name, body in calls.items():
        require(len(service.encoded(body)) + 4096 + 192 < 262144, "Prompt too large")
        if name.endswith("-B"):
            other = dict(body)
            del other["response_format"]
            require(other == calls[name[:-1] + "A"], "Different messages")
    scores = []
    for cases, folder in [(rows[1:71], None), (rows[71:], roles.reconcile.OUT)]:
        scores.append(roles.baseline(cases, reconcile_results.keys(folder)))
    require(
        scores
        == [
            dict(
                requested=71,
                current_exact=41,
                current_extra=0,
                current_miss=37,
                literal_exact=49,
                literal_extra=23,
                literal_miss=0,
                candidates=508,
                missing=0,
                lost=0,
            ),
            dict(
                requested=14,
                current_exact=10,
                current_extra=5,
                current_miss=10,
                literal_exact=13,
                literal_extra=11,
                literal_miss=3,
                candidates=111,
                missing=0,
                lost=0,
            ),
        ],
        "Changed baselines",
    )
    paths = trial.command(
        "git",
        "ls-files",
        "myrmia",
        "benchmarks",
        "plans/allocation/names-by-role.md",
        "plans/allocation/intent/development.json",
        "plans/allocation/intent/controls.json",
        "plans/allocation/directions-results/cases.json",
        "plans/allocation/reconciliation/*.json",
        "plans/allocation/reconciliation/freeze.sha256",
        "tests/test_name*.py",
    ).splitlines()
    require(
        all(str(f) in paths for base in ("benchmarks", "myrmia") for f in Path(base).rglob("*.py")),
        "Untracked code",
    )
    return dict(
        head=head,
        python=sys.version,
        seconds=1800,
        timeout=30,
        model=trial.MODEL,
        digest=trial.DIGEST,
        endpoint=trial.ENDPOINT,
        version="0.40.25",
        window=262144,
        hashes={
            name: trial.digest(Path(name).read_bytes())
            for name in paths
            if name.endswith((".py", ".md", ".sha256", ".json"))
        },
        baseline=scores,
        rows=[dict(row, mentions=list(roles.mentions(row["goal"], row["inputs"]))) for row in rows],
        order=list(calls),
        calls=calls,
    )


def check(raw_bytes, body, *, verifier=False):
    """A length stop can be measured but never supplies a decision."""
    raw = intent.envelope(raw_bytes)
    [choice] = raw["choices"]
    if verifier:
        require(
            type(choice.get("index", 0)) is int
            and choice.get("index", 0) == 0
            and raw.get("object", "chat.completion") == "chat.completion"
            and type(raw.get("created", 0)) is int
            and raw.get("created", 0) >= 0
            and isinstance(raw.get("id", "-"), str)
            and raw.get("id", "-").strip()
            and isinstance(raw.get("system_fingerprint", ""), str),
            "Malformed response metadata",
        )
    msg = choice["message"]
    text = msg["content"]
    finish = choice["finish_reason"]
    usage = raw["usage"]
    require(
        raw["model"] == trial.MODEL
        and msg["role"] == "assistant"
        and isinstance(text, str)
        and (verifier or text.strip())
        and finish in ("stop", "length"),
        "Unexpected reply",
    )
    require(
        all(type(usage[k]) is int for k in ("prompt_tokens", "completion_tokens", "total_tokens"))
        and 0 < usage["completion_tokens"] <= body["max_tokens"]
        and 0 < usage["prompt_tokens"] <= 262144 - body["max_tokens"]
        and usage["total_tokens"] == usage["prompt_tokens"] + usage["completion_tokens"],
        "Invalid usage",
    )
    if finish == "stop":
        if text.strip():
            service.public_result(raw, body)
    else:
        require(
            usage["completion_tokens"] == body["max_tokens"], "Incomplete generation accounting"
        )
    cached = usage.get("prompt_tokens_details", {}).get("cached_tokens")
    require(cached is None or 0 <= cached <= usage["prompt_tokens"], "Invalid cache")
    summary = service.reasoning_summary(raw)
    service.check_signal(summary, "none")
    text.encode("utf-8")
    visible = re.sub(r"\\u([0-9A-Fa-f]{4})", lambda m: chr(int(m[1], 16)), text).replace(r"\/", "/")
    require(not ollama_review.MARKER.search(visible), "Unexpected reasoning")
    feature = r"(?:schema|structured[ _-]outputs?|response[ _-]format|reasoning|thinking)"
    if verifier:
        # A correction may legitimately describe the draft's reasoning as invalid.
        feature = r"(?:schema|structured[ _-]outputs?|response[ _-]format|reasoning[ _-]effort|thinking[ _-]mode)"
    error = r"(?:unknown|unrecognized|unsupported|unavailable|invalid|not (?:support|allow|available|implemented|recogniz)|(?:doesn|isn|can)['’]t (?:support|allow)|cannot (?:support|use))"
    require(
        not re.search(
            rf"(?i){feature}.{{0,80}}{error}|{error}.{{0,80}}{feature}", " ".join(visible.split())
        ),
        "Unsupported feature",
    )
    return dict(reply=text, finish=finish, model=raw["model"], usage=usage, reasoning=summary)


@contextmanager
def limit(deadline):
    def expire(*args):
        raise TimeoutError("Study deadline")

    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("No time remaining")
    previous = signal.signal(signal.SIGALRM, expire)
    prior = signal.setitimer(signal.ITIMER_REAL, remaining)
    try:
        yield
        if time.monotonic() >= deadline:
            raise TimeoutError("Study deadline")
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        if prior[0]:
            signal.setitimer(
                signal.ITIMER_REAL,
                max(0.000001, prior[0] - (time.monotonic() - (deadline - remaining))),
            )


def idle(info):
    require(isinstance(info.get("active"), list), "Missing model roster")
    return info["active"] == []


def validate_service(info):
    require(not idle(info), "Expected the loaded model")
    require(info["version"] == {"version": "0.40.25"}, "Changed service")
    trial.loaded(info)
    return info


def validate_load(record):
    require(
        set(record) == {"model", "created_at", "response", "done", "done_reason"}
        and record["model"] == trial.MODEL
        and record["done"] is True
        and record["done_reason"] == "load"
        and record["response"] == "",
        "Unverified model load",
    )


def preload(out, deadline):
    with limit(min(deadline, time.monotonic() + 30)):
        body = dict(model=trial.MODEL, stream=False)
        trial.save(out / "load-request.json", body)
        record = trial.local("generate", body)
        trial.save(out / "load.json", record)
        validate_load(record)


def ready():
    return validate_service(service.verify_service())


def snapshot(out, phase, verifier, *, initial=False):
    if not verifier:
        return service.verify_service() if initial else ready()
    info = None
    try:
        info = trial.service()
        require(
            info["installed"]["digest"] == trial.DIGEST
            and info["version"] == {"version": "0.40.25"},
            "Service changed",
        )
        if initial and idle(info):
            return info
        return validate_service(info)
    except BaseException:
        trial.save(out / "failed-service.json", dict(phase=phase, when=time.time(), service=info))
        raise


def frozen_input(out, record):
    require(
        (out / "freeze.json").read_bytes()
        == json.dumps(record, ensure_ascii=False, indent=2).encode(),
        "Freeze mismatch",
    )
    return record


def chat_limit(record):
    """Legacy captures use 30 seconds. An attached draft can request its own cap."""
    seconds = (record or {}).get("chat_limit", 30)
    require(type(seconds) is int and seconds in (30, 300), "Unexpected diagnostic time limit")
    return seconds


def observe(out, name, body, deadline, *, verifier=False, frozen=None, validator=check):
    before = snapshot(out, name + " before", verifier)
    encoded = service.encoded(body)
    with (out / (name + ".request")).open("xb") as f:
        f.write(encoded)
    if frozen is not None:
        frozen_input(out, frozen)
        intent.clean(frozen["head"])
        require(
            all(
                trial.digest(Path(path).read_bytes()) == digest
                for path, digest in frozen["inputs"].items()
            )
            and (out / (name + ".request")).read_bytes() == encoded
            and frozen["wire"][name] == trial.digest(encoded),
            "Diagnostic input changed",
        )
    at = time.monotonic()
    seconds = chat_limit(frozen)
    if frozen is not None:
        require(deadline - at >= seconds, "Insufficient diagnostic time")
    cutoff = min(deadline, at + seconds)
    trial.save(
        out / (name + "-intent.json"), dict(when=time.time(), service=before, remaining=cutoff - at)
    )
    try:
        with limit(cutoff):
            r = service.request(body, out, name, cutoff - time.monotonic())
    finally:
        elapsed = time.monotonic() - at
        if verifier:
            trial.save(out / (name + "-duration.json"), dict(elapsed=elapsed))
    raw = (out / (name + ".raw")).read_bytes()
    result = validator(raw, body, verifier=verifier)
    require(r == json.loads(raw) and service.encoded(body) == encoded, "Changed exchange")
    after = snapshot(out, name + " after", verifier)
    trial.save(
        out / (name + ".json"),
        dict(
            result,
            elapsed=elapsed,
            when=time.time(),
            service=after,
            request=trial.digest(encoded),
            response=trial.digest(raw),
        ),
    )


def run(out, *, register=None, verifier=False, seconds=1800, validator=check, admit=nullcontext):
    register = register or registration
    start = time.monotonic()
    deadline = start + seconds
    name = "preflight"
    finished = []
    with (out / "attempt").open("x"):
        try:
            with limit(deadline):
                record = frozen_input(out, register())
                info = snapshot(out, "preflight", verifier, initial=True)
                trial.save(out / "before.json", info)
                if idle(info):
                    with admit("preload"):
                        preload(out, deadline)
                trial.save(out / "ready.json", snapshot(out, "ready", verifier))
                extra = {}
                if "wire" in record:
                    require(seconds == record["seconds"], "Changed deadline")
                    extra["frozen"] = record
                for name in record["order"]:
                    began = time.monotonic()
                    bound = record.get("reading_limit")
                    end = min(deadline, began + bound) if bound else deadline
                    with limit(end) if bound else nullcontext(), admit(name):
                        observe(
                            out,
                            name,
                            record["calls"][name],
                            end,
                            verifier=verifier,
                            validator=validator,
                            **extra,
                        )
                    if bound:
                        trial.save(
                            out / (name + "-reading.json"), dict(elapsed=time.monotonic() - began)
                        )
                    finished.append(name)
                    print(name, round(time.monotonic() - start, 2), flush=True)
                name = "postflight"
                trial.save(out / "after.json", snapshot(out, "postflight", verifier))
                require(register() == record, "Changed registration")
                seal = trial.files(out)
            trial.save(
                out / "complete.json",
                dict(finished=finished, elapsed=time.monotonic() - start, files=seal),
            )
        except BaseException as exc:
            trial.save(
                out / "stop.json",
                dict(
                    finished=finished,
                    stage=name,
                    error=type(exc).__name__,
                    elapsed=time.monotonic() - start,
                ),
            )
            raise


def verified(out, *, register=None, verifier=False, validator=check, include_elapsed=False):
    """Require the complete frozen batch, including postflight, before any verdict."""
    require(
        not (out / "stop.json").exists() and (out / "complete.json").is_file(),
        "Stopped or unfinished batch",
    )
    done = load(out / "complete.json")
    require(
        done["files"] == {k: v for k, v in trial.files(out).items() if k != "complete.json"},
        "Capture changed",
    )
    frozen = frozen_input(out, (register or registration)())
    require(
        done["finished"] == frozen["order"]
        and 0 < done["elapsed"] <= min(1800, frozen.get("seconds", 1800)),
        "Batch did not reconcile",
    )
    before = load(out / "before.json")
    require(
        before["version"] == {"version": "0.40.25"}
        and before["installed"]["digest"] == trial.DIGEST,
        "Preflight",
    )
    if not idle(before):
        validate_service(before)
        require(
            not (out / "load-request.json").exists() and not (out / "load.json").exists(),
            "Extra load",
        )
    else:
        require(
            load(out / "load-request.json") == dict(model=trial.MODEL, stream=False), "Load request"
        )
        validate_load(load(out / "load.json"))
    for path in ("ready.json", "after.json"):
        validate_service(load(out / path))
    replies = {}
    order = frozen["order"]
    require(
        {p.stem for p in out.glob("*.request")}
        == set(order)
        == {p.stem for p in out.glob("*.raw")},
        "Extra traffic",
    )
    for name in order:
        intent_record = load(out / (name + "-intent.json"))
        record = load(out / (name + ".json"))
        validate_service(intent_record["service"])
        validate_service(record["service"])
        body = frozen["calls"][name]
        sent = (out / (name + ".request")).read_bytes()
        raw = (out / (name + ".raw")).read_bytes()
        require(
            sent == service.encoded(body)
            and trial.digest(sent) == record["request"]
            and trial.digest(raw) == record["response"]
            and load(out / (name + "-status.json")) == dict(status=200)
            and 0 < record["elapsed"] <= intent_record["remaining"] <= chat_limit(frozen)
            and (
                "wire" not in frozen
                or (
                    intent_record["remaining"] == chat_limit(frozen)
                    and frozen["wire"][name] == trial.digest(sent)
                )
            ),
            "Invalid exchange",
        )
        if verifier:
            require(
                load(out / (name + "-duration.json")) == dict(elapsed=record["elapsed"]),
                "Duration changed",
            )
        reply = validator(raw, body, verifier=verifier)
        require(reply.items() <= record.items(), "Reply mismatch")
        replies[name] = dict(reply, elapsed=record["elapsed"]) if include_elapsed else reply
        if frozen.get("reading_limit"):
            reading = load(out / (name + "-reading.json"))["elapsed"]
            require(record["elapsed"] <= reading <= frozen["reading_limit"], "Reading deadline")
            if include_elapsed:
                replies[name]["reading"] = reading
    return frozen, replies


def grade(out):
    frozen, replies = verified(out)
    report = roles.evaluate(frozen["rows"], replies)
    return dict(winner=roles._eligible(report, replies), results=report)


def main(action, path):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    out = Path(path)
    if action == "freeze":
        config = registration()
        out.mkdir(mode=0o700)
        trial.save(out / "freeze.json", config)
    elif action == "run":
        run(out)
    elif action == "grade":
        print(json.dumps(grade(out), ensure_ascii=False, indent=2))
    else:
        raise ValueError("Use freeze, run or grade")


if __name__ == "__main__":
    os.umask(0o077)
    main(*sys.argv[1:])
