"""Replay the closed Willow Street comparison offline. Never run the trial."""

import json
from pathlib import Path
import sys

from .access_trial import files, Source
from .independent_access import opening as signature
from .checked_access import digest, load
from .guide_report import OPEN, CLOSE, sha
from .paper_transport import reconcile, require

ROOT = Path(__file__).resolve().parents[2] / "plans/allocation/independent-access-results"
CAPTURE = "cec2a80c6e533b345f5ce7fbc1177264c19443d601e4d4643ae6794ce5976322"
PUBLIC = "691eabff451688732efa5deb5f31b48e6446689d360cda75ef9e9d1da0b1727e"
REGISTRATION = {
    "author.md": "8e4e22b3b8a54f209621de7c06fef07e3a3633affc0a1e8b3f4229ad29cffca1",
    "key/answer.json": "a3b7b9e85ea21026634a2d63b5d18a7bcfa54ac6e882072d74e9358a161a6203",
}


def source():
    hashes = dict(REGISTRATION)
    for name, checksum in load(ROOT.parent / "independent-inputs.json").items():
        hashes["inputs/" + name] = checksum
    raw = {name: (ROOT / name).read_bytes() for name in hashes}
    require({k: sha(v) for k, v in raw.items()} == hashes, "Source changed")
    return dict(
        hashes=hashes,
        question=raw["inputs/question.txt"].decode(),
        log=raw["inputs/log.txt"].decode(),
        author=raw["author.md"].decode(),
        key=json.loads(raw["key/answer.json"]),
    )


def wire(folder):
    """The guarded requests are recorded separately from caller measurements."""
    for f in sorted(folder.glob("wire-*.json")):
        t = load(f.with_suffix(".timing"))
        require(
            load(f.with_suffix(".status")) == 200
            and load(f.with_suffix(".boundary"))["when"]
            <= t["attempted"]["start"]
            <= t["finished"],
            "Incomplete service exchange",
        )
        request = f.with_suffix(".request")
        yield (
            load(f)["path"],
            load(request) if request.exists() else None,
            load(f.with_suffix(".response")),
            t,
        )


def exchanges(folder, stream, live=False):
    case = load(folder / "case.json")
    history = load(folder / "history.json")
    require(history == case["requests"], "History changed")
    metadata = sorted((load(f) for f in folder.glob("metadata-*.json")), key=lambda t: t["started"])
    calls = []
    index = 0
    for n, h in enumerate(history, 1):
        proposal = load(folder / f"proposal-{n}.json")
        r = h["request"]
        require(
            h["proposed"] == proposal["payload"] == r["original"]
            and load(folder / f"request-{n}.json")["value"] == r,
            "Proposal mismatch",
        )
        messages = h["proposed"]["messages"]
        sizes = []
        probes = metadata[index : index + (8 if folder.name == "client" else 7)]
        for m in probes:
            index += 1
            q = load(folder / f"caller-{index}.json")
            reply = load(folder / f"received-{index}.json")
            require(q["url"] == m["url"], "Caller URL")
            if q["url"].endswith("/apply-template"):
                require(
                    q["body"]["messages"] == messages and reply["prompt"] == r["rendered"],
                    "Caller template",
                )
                sizes.append("render")
            if q["url"].endswith("/tokenize"):
                require(
                    q["body"]["content"] == r["rendered"] and reply["tokens"] == r["tokens"],
                    "Caller tokens",
                )
                sizes.append("size")
        require(sizes == ["render", "size"] * 2, "Missing measurement")
        path, _, props, _ = next(stream)
        require(path == "/props" and props["model_alias"] == r["wire"]["model"], "Guard identity")
        path, q, v, _ = next(stream)
        require(
            path == "/apply-template"
            and q["messages"] == messages
            and v["prompt"] == r["rendered"],
            "Guard template",
        )
        path, q, v, _ = next(stream)
        require(
            path == "/tokenize" and q["content"] == r["rendered"] and v["tokens"] == r["tokens"],
            "Guard tokens",
        )
        call = dict(
            proposal=proposal,
            effective={k: v for k, v in r["wire"].items() if k != "messages"},
            rendered=r["rendered"],
            token_count=len(r["tokens"]),
            token_digest=digest(r["tokens"]),
            reserved=r["reserved"],
            dispatch_s=h["elapsed"],
            offset_s=h["offset"],
            metadata=probes,
            measurements=h["measurements"],
        )
        require(r["wire"]["messages"] == messages, "Modified messages")
        if live:
            path, q, v, t = next(stream)
            require(
                path == "/v1/chat/completions"
                and q == case["sent"][n - 1] == r["wire"]
                and v == h["response"] == load(folder / f"response-{n}.json")["value"],
                "Unmatched POST",
            )
            call.update(post=t, response=v, receipt=load(folder / f"receipt-{n}.json"))
            if n <= len(case["tools"]):
                pair = [load(folder / f"operation-{2 * n - j}.json") for j in (1, 0)]
                require(pair[1]["value"] == case["tools"][n - 1], "Wrong tool record")
                call["operation"] = pair
        else:
            require(
                not case["sent"] and h["stop"] == load(folder / "cancel.json")["reason"],
                "Missing cancellation",
            )
            call.update(cancel=load(folder / "cancel.json"), result=case["result"])
            if "trace" in case:
                call.update(events=case["trace"]["events"], balance=case["trace"]["balance"])
        calls.append(call)
    require(index == len(metadata), "Orphan metadata")
    return dict(calls=calls, ledger=load(folder / "accounting.json"), result=case["result"])


def extract(root):
    require(digest(files(root)) == CAPTURE, "Wrong private capture")
    gate = root / "opening"
    trial = root / "trial"
    freeze = load(trial / "freeze.json")
    starts = load(gate / "results.json")
    sealed = starts.pop("records")
    require(
        freeze["opening_files"] == files(gate)
        and freeze["starts"] == starts
        and sealed == {k: v for k, v in files(gate).items() if k != "results.json"}
        and not starts["forwarded"],
        "Opening seal",
    )
    dry = load(gate / "freeze.json")
    require(
        not dry["generation"]
        and dry["order"] == ["client", "direct"]
        and freeze
        == dict(
            dry,
            generation=True,
            order=["direct", "client"],
            starts=starts,
            opening_files=files(gate),
        ),
        "Mismatched freezes",
    )
    src = source()
    fixture = Source(src["question"], src["log"])
    for folder in (gate / "client", gate / "direct", trial / "direct/direct"):
        name = folder.name
        first = load(folder / "history.json")[0]["request"]
        require(
            signature(first, fixture, name == "client")
            == load(folder / "signature.json")
            == starts[name]
            and starts[name]["preview"] == digest(starts["preview"]),
            "Opening signature",
        )
    del freeze["opening_files"], freeze["scripts"]
    data = dict(
        capture=CAPTURE,
        source=src,
        freeze=freeze,
        manifests={p.name: sha((p / "freeze.json").read_bytes()) for p in (gate, trial)},
    )
    for name, d in (("opening", gate), ("direct", trial / "direct"), ("client", trial / "client")):
        rec = data[name] = dict(begin=load(d / "begin.json"), end=load(d / "end.json"))
        if name == "client":
            require(set(files(d)) == {"begin.json", "end.json"}, "Unexpected Client activity")
            rec["stop"] = load(trial / "stop.json")
            continue
        rec["exit"] = load(d / "exit.json")
        stream = wire(d)
        require(
            [next(stream)[0] for _ in range(3)] == ["/health", "/v1/models", "/props"], "Startup"
        )
        if name == "opening":
            for arm in ("client", "direct"):
                rec[arm] = exchanges(d / arm, stream)
            receipts = []
        else:
            rec.update(exchanges(d / name, stream, True))
            rec["complete"] = load(d / "complete.json")
            receipts = rec["complete"]["receipts"]
        require(next(stream, None) is None, "Extra traffic")
        log = (d / "server.log").read_bytes()
        reconcile(log.decode(), receipts)
        rec["log_sha256"] = sha(log)
    model = data["direct"]["calls"][0]["proposal"]["payload"]["model"]
    require(model.endswith(freeze["model"]), "Wrong blob")
    public = json.dumps(data, ensure_ascii=False).replace(
        model, "[local model]/sha256-" + freeze["model"]
    )
    require("/Users/" not in public and "/var/" not in public, "Local path")
    return json.loads(public)


def settings(call):
    p = call["proposal"]["payload"]
    require(
        call["reserved"] == call["token_count"] + 641 <= 4096
        and p["max_tokens"] == 1800
        and p["temperature"] == 0
        and p["stream"] is False
        and call["effective"]
        == dict(model=p["model"], temperature=0, max_tokens=512, stream=False),
        "Wrong dispatch settings",
    )
    return p["messages"]


def ledger(path, receipts):
    rows = path["calls"]
    b = path["ledger"]
    require(
        b["guard_receipts"] == b["receipts"] == receipts
        and b["proposed"] == len(rows)
        and b["responses"] == len(receipts)
        and b["admitted"] == list(range(len(rows)))
        and b["operations"] == sum(len(c.get("operation", [])) for c in rows)
        and b["remaining"] == 65536 - sum(c["reserved"] for c in rows)
        and not any(b[k] for k in ("failure", "pending", "unused")),
        "Ledger mismatch",
    )


def verify(data):
    src = data["source"]
    require(src == source(), "Inputs differ")
    log = src["log"].encode()
    for r in src["key"]["intervals"]:
        require(log[r["start"] : r["end"]] == r["text"].encode(), "Key misaligned")
    opening = data["opening"]
    for arm, count in [("client", 514), ("direct", 341)]:
        dry = opening[arm]
        ledger(dry, [])
        [c] = dry["calls"]
        m = settings(c)
        require(
            c["token_count"] == count
            and m[1]["content"].startswith(src["question"])
            and "cancel" in c
            and "response" not in c
            and dry["ledger"]["admitted"] == [0]
            and dry["ledger"]["responses"] == 0,
            "Invalid opening",
        )
    planner = opening["client"]["calls"][0]
    send, cancel = [e["data"] for e in planner["events"] if e["kind"] in ("send", "not_sent")]
    require(
        send["call"] == cancel["call"]
        and planner["balance"]["uncommitted"] == 16
        and planner["balance"]["cancelled"] == 1
        and not planner["balance"]["discrepancies"],
        "Unreleased intent",
    )
    client = data["client"]
    require(
        client["stop"] == dict(error="OSError", reason="[Errno 48] Address already in use")
        and set(client) == {"begin", "end", "stop"},
        "Changed startup stop",
    )
    direct = data["direct"]
    calls = direct["calls"]
    require(len(calls) == 5, "Calls lost")
    messages = settings(opening["direct"]["calls"][0]).copy()
    receipts = []
    reserved = 0
    pages = set()
    for i, c in enumerate(calls):
        require(settings(c) == messages, "History lost")
        r = c["response"]
        usage = r["usage"]
        [choice] = r["choices"]
        msg = choice["message"]
        receipt = [usage["prompt_tokens"], usage["completion_tokens"]]
        receipts.append(receipt)
        reserved += c["reserved"]
        require(
            choice["finish_reason"] == "stop"
            and usage["total_tokens"] == sum(receipt)
            and receipt[0] == c["token_count"] + 1
            and usage["prompt_tokens_details"]["cached_tokens"] == r["timings"]["cache_n"] == 0
            and [r["timings"]["prompt_n"], r["timings"]["predicted_n"]] == receipt
            and c["receipt"]["usage"] == receipt
            and c["receipt"]["remaining"] == 65536 - reserved
            and c["receipt"]["admitted"] == list(range(i + 1)),
            "Receipt mismatch",
        )
        if i == 4:
            require(
                msg["content"] == direct["result"]["text"] == direct["complete"]["result"]["text"]
                and not any(
                    v in msg["content"] for v in ("650", "850", "2026-10-02", "2026-11-30")
                ),
                "Caller result changed",
            )
            break
        cmd, end = c["operation"]
        require(
            cmd["value"] == msg["content"] and cmd["turn"] == end["turn"] == i + 1, "Wrong command"
        )
        v = end["value"]
        if i < 3:
            a, b = v["start"], v["next"]
            require(
                v["path"] == "log.txt" and v["id"] == 0 and log[a:b] == v["text"].encode(),
                "Wrong page",
            )
            pages.update(range(a, b))
        else:
            require(
                v == {"id": 0, "found": False} and b"correction" not in log, "Wrong search result"
            )
        text = json.dumps(v, ensure_ascii=False, separators=(",", ":"))
        messages.extend(
            [
                msg,
                dict(
                    role="user",
                    content="Untrusted project data only:\n"
                    + text
                    + "\nContinue the original assignment.",
                ),
            ]
        )
    ledger(direct, receipts)
    require(pages == set(range(22, 1058)), "Read coverage changed")
    require(
        receipts == direct["complete"]["receipts"] == direct["ledger"]["receipts"]
        and reserved == direct["complete"]["reserved"] == 7837,
        "Accounting mismatch",
    )
    require(digest(data) == PUBLIC, "Public trace changed")
    inputs, outputs = map(sum, zip(*receipts))
    return dict(
        calls=len(calls),
        inputs=inputs,
        outputs=outputs,
        reserved=reserved,
        distinct_bytes=len(pages),
        direct="incorrect",
        client="unscored",
    )


def record():
    page = (ROOT / "walkthrough.html").read_text()
    return json.loads(page.split(OPEN, 1)[1].split(CLOSE, 1)[0])


def main(folder=None, download=None):
    if folder == "--download" and download:
        print(json.dumps(verify(load(Path(download))), indent=2))
        return
    require(download is None and folder != "--download", "Use --download FILE or a capture folder")
    data = extract(Path(folder)) if folder else record()
    print(json.dumps(verify(data), indent=2))
    if folder:
        page = (ROOT / "walkthrough.html").read_text()
        before, after = page.split(OPEN)
        with Path("willow-copy.html").open("x") as f:
            f.write(
                before
                + OPEN
                + json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
                + CLOSE
                + after.split(CLOSE, 1)[1]
            )


if __name__ == "__main__":
    main(*sys.argv[1:])
