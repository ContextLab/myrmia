"""First-outcome observer for the matched local verification study. No scoring here."""

import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sys
import time

HOST = "127.0.0.1"
PORT = 18543
ENDPOINT = f"http://{HOST}:{PORT}/v1"


def dump(path, data):
    with path.open("x", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, indent=2)


def read(path):
    return json.loads(Path(path).read_bytes())


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rpc(path, payload=None, timeout=5):
    con = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
    try:
        body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode()
        con.request(
            "GET" if body is None else "POST", path, body, {"Content-Type": "application/json"}
        )
        response = con.getresponse()
        data = json.loads(response.read())
        if response.status != 200:
            raise RuntimeError(
                f"{path} returned HTTP {response.status}: " + str(data.get("error"))[:450]
            )
        return data
    finally:
        con.close()


def direct_payload(case, model):
    prompt = case["prompt"]
    for name, text in case["files"].items():
        prompt += f"\n\n--- BEGIN FILE {name} ---\n{text}\n--- END FILE {name} ---"
    return dict(
        model=model,
        messages=[dict(role="user", content=prompt)],
        temperature=0.2,
        reasoning_effort="none",
        stream=False,
        max_tokens=4096,
    )


def direct(case, p, model):
    payload = direct_payload(case, model)
    dump(p / "ask.json", payload)
    # Conservative byte bound for this tokenizer and the one-message template.
    if len(payload["messages"][0]["content"].encode()) + 4096 + 512 > 32768:
        return dict(status="overflow")
    data = rpc("/v1/chat/completions", payload, 600)
    choice = data["choices"][0]
    text = choice["message"].get("content")
    valid = data.get("model") == model
    if not isinstance(text, str) or re.search(r"</?think>", text, re.I):
        text = None
    return dict(
        status="returned" if text is not None and valid else "unconfirmed",
        text=text,
        finish=choice.get("finish_reason"),
        model=data.get("model"),
        usage=data.get("usage"),
        timings=data.get("timings"),
    )


def attempt(arm, case, p, model):
    start = time.monotonic()
    client = None
    before = set()
    try:
        if arm == "direct":
            result = direct(case, p, model)
        else:
            from myrmia import Client

            client = Client(Path(arm) / "state")
            before = {s["id"] for s in client.submissions()}
            wid_file = Path(arm) / "worker.json"
            if not wid_file.exists():
                assert client.discover(endpoint=ENDPOINT) == [model]
                dump(wid_file, client.add_worker(model, endpoint=ENDPOINT))
            args = dict(prompt=case["prompt"], worker=read(wid_file), sole_model=True)
            if case["files"]:
                args["files"] = case["files"]
            dump(p / "ask.json", args)
            result = dict(status="returned", text=client.ask(**args))
    except Exception as exc:
        result = dict(status="exception", type=type(exc).__name__, message=str(exc))
    result["seconds"] = time.monotonic() - start
    dump(p / "first.json", result)
    if client:
        try:
            new = [s for s in client.submissions() if s["id"] not in before]
            dump(p / "submissions.json", new)
            if len(new) == 1:
                sub = new[0]
                dump(p / "trace.json", client.trace(sub["id"]))
                dump(p / "usage.json", client.usage(sub["id"]))
                for name, body in case["files"].items():
                    assert client.original(sub["id"], name) == body.encode()
                if sub["run_id"]:
                    run = client.run(sub["run_id"])
                    for n, file in enumerate(run.artifacts()):
                        (p / f"opened-{n}").write_bytes(file.read_bytes())
                    dump(p / "events.json", run.events())
        finally:
            client.close()


def group(folder):
    freeze = read("freeze.json")
    assert all(digest(k) == v for k, v in freeze["hashes"].items())
    spec = next(b for b in freeze["order"] if b["group"] == folder)
    arm = spec["arm"]
    model = os.environ["LOCAL_STUDY_MODEL"]
    assert Path(model).name == freeze["model"]
    plan = read("requests.json")
    for i in spec["ids"]:
        case = plan[i - 1]
        assert case["id"] == i and set(case) == {"id", "prompt", "files"}
        p = Path(folder) / f"{i:02}"
        p.mkdir()
        server = p.parent / "server.log"
        dump(
            p / "start.json",
            dict(utc=time.time(), offset=server.stat().st_size, freeze=digest("freeze.json")),
        )
        print(time.strftime("%FT%TZ", time.gmtime()), folder, i, "start", flush=True)
        try:
            attempt(arm, case, p, model)
        except Exception as exc:
            dump(p / "capture-error.json", dict(type=type(exc).__name__, message=str(exc)))
        dump(p / "end.json", dict(utc=time.time(), offset=server.stat().st_size))
        print(time.strftime("%FT%TZ", time.gmtime()), folder, i, "end", flush=True)


if __name__ == "__main__":
    group(sys.argv[1])
