"""One single-use five-arm comparison. No grading or access to answer labels here."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
import time
import traceback
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks import short_observe, short_papers as short
from myrmia import DocumentOptions

from . import (
    isolated_service as service,
    isolated_trial as smoke,
    observe,
    reader_capacity as controls,
)
from .isolated_service import require
from .isolated_trial import trial

ROOT = controls.study.ROOT / ".benchmarks/reader-capacity"
SERIES = ROOT / "series"
PLAN = controls.PUBLIC / "live.md"
ORDER = "AWDSP"


def settings(key):
    require(key in list(ORDER), "Invalid arm")
    if key == "D":
        return None
    return dict(shared_pool=key in "WP", section_bytes=96000 if key in "WS" else 12000)


def read(path):
    return json.loads(path.read_bytes())


def hashes(folder):
    return {p.name: trial.digest(p.read_bytes()) for p in sorted(folder.glob("*.json"))}


def inputs():
    row, packet = controls.target()
    return dict(
        row,
        order=ORDER,
        settings={k: settings(k) for k in ORDER},
        plan=trial.digest(PLAN.read_bytes()),
        model=trial.MODEL,
        digest=trial.DIGEST,
    ), packet


@contextmanager
def dedicated(server):
    # Both existing observers consult the same endpoint constant. Restrict this
    # change to the single-threaded experiment driver and restore on failure.
    require(
        server.endpoint.startswith("http://127.0.0.1:") and server.endpoint != trial.ENDPOINT,
        "Not private",
    )
    with patch.object(trial, "ENDPOINT", server.endpoint):
        yield


def collect(server, folder, packet, arm):
    options = settings(arm)
    wire = observe.Wire()
    post = wire.post
    attempted = False

    def dispatch(url, *args, **kwargs):
        nonlocal attempted
        require(url == server.endpoint + "/chat/completions", "Wrong endpoint")
        if not attempted:
            publish(folder / "dispatch.json", dict(arm=arm, attempted=True))
            attempted = True
        return post(url, *args, **kwargs)

    wire.post = dispatch
    with dedicated(server):
        if arm == "D":
            monitor = smoke.Observer(server)
            wire.post = monitor.wrap(wire.post, "chat")
            try:
                data = observe.direct(packet, wire)
            finally:
                trial.save(folder / "wire.json", monitor.close())
            require(not monitor.failed, "Incomplete direct observation")
            trial.save(folder / "capture.json", data)
            flags = wire.flags
        else:
            worker = SimpleNamespace(
                folder=folder,
                endpoint=server.endpoint,
                client_home=server.client_home,
                owner=server.owner,
            )
            with patch.object(smoke.adapter, "_post_json", wire):
                data = smoke.collect(
                    worker,
                    packet,
                    shared_pool=options["shared_pool"],
                    paragraph_labels=False,
                    documents=DocumentOptions(section_bytes=options["section_bytes"]),
                )
            flags = wire.check(data["trace"])
        require(not wire.failed, "Failed transport")
        trial.save(folder / "flags.json", flags)


def direct(data, wire, flags, packet, endpoint):
    [event] = wire
    require("pending" not in event and "model" in event, "Incomplete direct observation")
    record = data["record"]
    payload = short_observe.direct_payload(short.request(packet))
    usage = record["usage"]
    smoke.verify_usage(usage, payload["max_tokens"])
    require(
        record["payload"] == payload
        and event["kind"] == "chat"
        and "error" not in event
        and event["url"] == endpoint + "/chat/completions"
        and event["model"] == data["reported_model"] == trial.MODEL
        and event["payload"] == smoke.digest(payload)
        and event["content"] == smoke.digest(record["content"] or "")
        and event["tools"] == smoke.digest(record["tools"] or [])
        and event["finish"] == record["finish"]
        and event["usage"] == usage
        and data["flags"] == flags
        and len(flags) == 1
        and data["calls"] == 1
        and data["input"] == usage["prompt_tokens"]
        and data["generated"] == usage["completion_tokens"]
        and data["usd"] == 0,
        "Direct observation mismatch",
    )
    smoke.group_review.check_signal(event["reasoning"], "none")
    eligible = (
        record["finish"] == "stop"
        and not flags[0]
        and not record["tools"]
        and data["seconds"] <= 180
    )
    require(
        data["answer"] == (record["content"] if eligible else None), "Direct eligibility changed"
    )
    return dict(
        calls=1,
        input=data["input"],
        generated=data["generated"],
        seconds=round(data["seconds"], 3),
        delivered=int(record["content"] is not None),
    ), data["answer"]


def audit(folder, arm, packet, endpoint):
    require(
        read(folder / "dispatch.json") == dict(arm=arm, attempted=True),
        "Changed comparison setting",
    )
    data = read(folder / "capture.json")
    wire = read(folder / "wire.json")
    flags = read(folder / "flags.json")
    if arm == "D":
        summary, answer = direct(data, wire, flags, packet, endpoint)
    else:
        summary = smoke.audit(data, wire, endpoint, packet, paragraph_labels=False)
        trace = data["trace"]
        config = trace["request"]["options"]
        opts = settings(arm)
        require(
            config["shared_pool"] is opts["shared_pool"]
            and config["documents"] == repr(DocumentOptions(section_bytes=opts["section_bytes"]))
            and config["format"] == "auto"
            and config["check"] is None
            and not any(
                config.get(k)
                for k in (
                    "queue_only",
                    "has_project",
                    "allow_cloud",
                    "protect_tree_recheck",
                    "preserve_recheck",
                    "project_tokenizer",
                )
            ),
            "Changed comparison setting",
        )
        sends = controls.rows(trace, "send")
        require(all("paragraph_labels" not in s for s in sends), "Unexpected labels")
        require(set(flags) <= {s["call"] for s in sends}, "Unknown flagged call")
        answer = (
            observe.accepted(trace, flags, data["returned"])
            if data["returned"] is not None
            else None
        )
        summary["continuations"] = sum("pool_parent" in s for s in sends)
    summary.update(
        eligible=answer is not None,
        cached=data["cached"],
        reasoning=data["reasoning"],
        flagged=sum(bool(x) for x in (flags.values() if isinstance(flags, dict) else flags)),
    )
    return summary, answer


def check_snapshot(info, loaded):
    require(
        info["version"] == dict(version=service.VERSION)
        and info["installed"]["name"] == trial.MODEL
        and info["installed"]["digest"] == trial.DIGEST,
        "Service mismatch",
    )
    service.headroom(info["resources"], loading=not loaded)
    if loaded:
        service.verify_active(info["active"])
    else:
        require(info["active"] == [], "Expected cold service")


def run_arm(server, folder, packet, arm):
    folder.mkdir(mode=0o700)
    trial.save(folder / "before.json", server.snapshot(loaded=True))
    try:
        collect(server, folder, packet, arm)
    finally:
        trial.save(folder / "after.json", server.snapshot(loaded=True))
    summary, _ = audit(folder, arm, packet, server.endpoint)
    trial.save(folder / "summary.json", summary)
    return summary


def execute(folder, manifest, packet):
    trial.save(folder / "input.json", manifest)
    collect_arms(folder, manifest, packet)


def publish(path, data):
    """Replay uses marker existence. Only link a closed, fully written file."""
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as file:
        temp = Path(file.name)
        try:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.close()
            os.link(temp, path)
        finally:
            temp.unlink()


def collect_arms(folder, manifest, packet, *, verify_arm=None):
    seals = {}
    with service.isolated(folder) as server:
        cold = server.snapshot(loaded=False)
        trial.save(folder / "cold.json", dict(endpoint=server.endpoint, **cold))
        check_snapshot(cold, False)
        trial.save(folder / "preload.json", dict(start=time.time()))
        started = time.monotonic()
        result = server.control("generate", dict(model=trial.MODEL, stream=False))
        require(
            result["done"] and result["model"] == trial.MODEL and not result.get("response"),
            "Bad preload",
        )
        trial.save(
            folder / "loaded.json",
            dict(preload_seconds=time.monotonic() - started, **server.snapshot(loaded=True)),
        )
        for arm in manifest.get("order", ORDER):
            print("Starting", arm, flush=True)
            summary = run_arm(server, folder / arm, packet, arm)
            if verify_arm:
                verify_arm(folder, arm)
            seals[arm] = hashes(folder / arm)
            publish(folder / (arm + ".json"), seals[arm])
            print(arm, summary, flush=True)
    trial.save(folder / "closed.json", dict(clean=True))
    require(
        all(hashes(folder / k) == v == read(folder / (k + ".json")) for k, v in seals.items()),
        "Changed capture",
    )
    publish(folder / "complete.json", hashes(folder))


def run():
    require(not trial.command("git", "status", "--porcelain"), "Use a clean checkout")
    manifest, packet = inputs()
    manifest["commit"] = trial.command("git", "rev-parse", "HEAD")
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not SERIES.exists(), "Attempt exists")
    service.headroom(service.resources(ROOT), loading=True)
    SERIES.mkdir(mode=0o700)
    try:
        execute(SERIES, manifest, packet)
    except BaseException as exc:
        stopped(SERIES, exc)
        raise


def stopped(folder, exc, order=ORDER):
    trial.save(
        folder / "failure.json",
        dict(
            error=type(exc).__name__,
            location=[
                f"{Path(f.filename).name}:{f.name}:{f.lineno}"
                for f in traceback.extract_tb(exc.__traceback__)[-5:]
            ],
            closed=[k for k in order if (folder / (k + ".json")).exists()],
            attempted=[k for k in order if (folder / k / "dispatch.json").exists()],
            opened=[k for k in order if (folder / k).exists()],
            seals=hashes(folder),
        ),
    )


def replay(folder=SERIES, *, assignment=None):
    manifest, packet = inputs() if assignment is None else assignment
    order = manifest["order"]
    proof = hashes(folder)
    if (folder / "failure.json").exists():
        failure = read(folder / "failure.json")
        proof.pop("failure.json")
        keys = "".join(failure["closed"])
        require(
            proof == failure["seals"]
            and order.startswith(keys)
            and list(keys) == [k for k in order if (folder / (k + ".json")).exists()]
            and failure["attempted"]
            == [k for k in order if (folder / k / "dispatch.json").exists()]
            and failure["opened"] == [k for k in order if (folder / k).exists()]
            and failure["attempted"][: len(keys)] == list(keys)
            and len(failure["opened"]) <= len(keys) + 1
            and "complete.json" not in proof,
            "Changed stop",
        )
        require(keys or assignment is not None, "No completed observations")
    else:
        proof.pop("complete.json", None)
        require(
            proof == read(folder / "complete.json")
            and read(folder / "closed.json") == dict(clean=True),
            "Incomplete series",
        )
        keys = order
    saved = read(folder / "input.json")
    require(saved == dict(manifest, commit=saved["commit"]), "Assignment changed")
    if not keys:
        return saved, packet, {}
    cold = read(folder / "cold.json")
    check_snapshot(cold, False)
    check_snapshot(read(folder / "loaded.json"), True)
    results = {}
    for arm in keys:
        case = folder / arm
        require(read(folder / (arm + ".json")) == hashes(case), "Sealed observation changed")
        for name in ("before", "after"):
            check_snapshot(read(case / (name + ".json")), True)
        summary, answer = audit(case, arm, packet, cold["endpoint"])
        require(summary == read(case / "summary.json"), "Audit changed")
        results[arm] = (summary, answer)
    return saved, packet, results


if __name__ == "__main__":
    os.umask(0o077)
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1:] == ["run"]:
        run()
    elif sys.argv[1:] == ["replay"]:
        print(json.dumps({k: s for k, (s, _) in replay()[2].items()}, indent=2))
    else:
        raise SystemExit("Choose run or offline replay")
