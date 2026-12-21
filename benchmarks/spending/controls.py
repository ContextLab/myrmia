"""Text parity controls on immutable development copies, independent of production."""

from contextlib import nullcontext
import json
import random
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from machines import ROOT, ENDPOINT, SMALL, OPTIONS, digest, dump, read, rpc, service
from qasper import pilot

sys.path.insert(0, str(ROOT / "base"))
from myrmia import Client, DocumentOptions, project  # noqa: E402
from tests.test_models import reply  # noqa: E402

WINDOW = 4096
CALLS = 16

FIXTURES = [
    (
        "read",
        "What was the final count in the Bay field log? Cite the date, the original entry and the correction.",
        "log.txt",
        "Opening visit, July 1. Bay count 37.\n"
        + "".join(
            f"July {d}, point {k}, count {k + d}, conditions fair.\n"
            for d in range(2, 19)
            for k in range(13)
        )
        + "Bay correction July 19. The final count is 42.",
    ),
    (
        "edit",
        "Change the heading to Visitor totals in report.py, run it and return the edited file and its output.",
        "report.py",
        'print("Totals")\nprint(41+9)\n',
    ),
]

# Revisit an overlapping range with a different offset, not the same command twice.
PROBES = [
    {"list": 0},
    {"read": 0, "offset": 999999},
    {"read": 0, "offset": 0},
    {"read": 0, "find": "Bay correction"},
    {"read": 0, "offset": 1},
]


def client(path, item, *, scripted=False):
    name, question, filename, text = item
    data = path / "input"
    data.mkdir()
    (data / filename).write_text(text)
    with Client(path / "state") as c:
        worker = c.add_worker(str(SMALL), endpoint=ENDPOINT)
        start = time.monotonic()
        try:
            output = dict(
                text=c.ask(
                    question,
                    worker=worker,
                    project=data,
                    documents=DocumentOptions(context=WINDOW),
                    sole_model=True,
                )
            )
        except Exception as exc:
            output = dict(error=type(exc).__name__, detail=str(exc))
        output["seconds"] = time.monotonic() - start
        if not scripted:
            dump(path / "first.json", output)
        sub = c.submissions()[0]
        trace = c.trace(sub["id"])
        if not scripted:
            dump(path / "trace.json", trace)
        return trace


def inputs(trace):
    return [e["data"] for e in trace["events"] if e["kind"] == "send"]


def initial(trace):
    sends = inputs(trace)
    if not sends:
        return None
    prompt = sends[0]["payload"]["messages"][-1]["content"]
    for help_text in (project.HELP, project.SHORT):
        if help_text in prompt:
            # Only the general tool help and fresh file view may cross over.
            tail = prompt.split(help_text, 1)[1]
            marker = '\n{"count":'
            if marker in tail:
                raw = tail[tail.index(marker) + 1 :]
                info, _ = json.JSONDecoder().raw_decode(raw)
                return help_text + "\n" + project.compact(info)
    raise ValueError("Cannot reproduce initial source view")


def preview(item):
    """Transport-only rehearsal. Never consume a model decision or an answer key."""
    with (
        TemporaryDirectory() as tmp,
        patch(
            "myrmia.controller.Controller.transport_slot", create=True, return_value=nullcontext()
        ),
        patch("myrmia.documents._get_json", return_value={}),
        patch("myrmia.workers.openai_compat._post_json") as post,
    ):
        scripted = ['{"title":"Analysis","subtasks":[]}']
        if item[0] == "read":
            scripted += ["MYRMIA " + json.dumps(op) for op in PROBES]
        post.side_effect = [
            dict(reply(x), model=str(SMALL)) for x in scripted + ["42", 'PASS "42"']
        ]
        trace = client(Path(tmp), item, scripted=True)
        return initial(trace), [
            e["data"]["result"] for e in trace["events"] if e["kind"] == "workspace"
        ]


class DirectFiles:
    """Same source and scratch operations. No checker or planner."""

    def __init__(self, folder, item):
        self.root = folder / "snapshot"
        self.files = project.snapshot(self.root, [(item[2], item[3].encode())])
        self.notes = []
        self.previous = set()

    def event(self, kind, **data):
        if kind != "note":
            raise ValueError("Unavailable operation")
        self.notes.append(dict(data=data))

    def current_source_events(self, kind):
        return self.notes if kind == "note" else []

    def command(self, content):
        try:
            obj = json.loads(content.strip()[7:])
            key = json.dumps(obj, sort_keys=True)
            if key in self.previous:
                raise ValueError(
                    "No progress from repeated operation. Change the range or report the missing evidence."
                )
            if isinstance(obj, dict) and "notes" not in obj:
                self.previous.add(key)
            return project.command(self, {"kind": "direct"}, obj, None)
        except (ValueError, TypeError, KeyError, RecursionError) as exc:
            return dict(error=str(exc)[:240])


def direct(path, item, view):
    files = DirectFiles(path, item)
    prefix = [
        dict(role="system", content=(ROOT / "direct.txt").read_text().strip()),
        dict(role="user", content=item[1] + "\n" + view),
    ]
    exchanges = []
    deadline = time.monotonic() + 600
    for i in range(CALLS):
        # Byte budgeting and the server's single unshiftable 4096-token context
        # independently cap each send. Retain whole exchanges only.
        while True:
            messages = prefix + sum(exchanges, [])
            room = WINDOW - 256 - sum(len(m["content"].encode()) + 24 for m in messages)
            if not exchanges or room >= 512:
                break
            exchanges.pop(0)
        if room < 128 or time.monotonic() >= deadline:
            return dict(error="context or time")
        payload = dict(
            model=str(SMALL),
            messages=messages,
            temperature=0,
            stream=False,
            max_tokens=min(1800, room),
        )
        dump(path / f"ask-{i}.json", payload)
        response = rpc("/v1/chat/completions", payload, max(0.001, deadline - time.monotonic()))
        choice = response["choices"][0]
        text = choice["message"].get("content")
        dump(
            path / f"reply-{i}.json",
            dict(
                text=text,
                usage=response.get("usage"),
                model=response.get("model"),
                finish=choice["finish_reason"],
            ),
        )
        if response.get("model") != str(SMALL) or not text or choice["finish_reason"] != "stop":
            return dict(error="unsupported reply")
        if not text.strip().startswith("MYRMIA "):
            return dict(text=text)
        if text.strip()[7:].lstrip().startswith('{"question"'):
            return dict(clarification=text)
        result = files.command(text)
        dump(path / f"tool-{i}.json", result)
        exchanges.append(
            [
                dict(role="assistant", content=text),
                dict(role="user", content=project.compact(result)),
            ]
        )
    return dict(error="call ceiling")


def scripted():
    packet = FIXTURES[0]
    view, results = preview(packet)
    with TemporaryDirectory() as tmp:
        files = DirectFiles(Path(tmp), packet)
        comparison = [files.command("MYRMIA " + json.dumps(op)) for op in PROBES]
        assert view and results == comparison and "error" in results[1]
        assert "Bay correction" in results[3]["text"] and "Opening"[1:] in results[4]["text"]
    return dict(view=view, results=results, edit_view=preview(FIXTURES[1])[0])


def run():
    OPTIONS[OPTIONS.index("-c") + 1] = str(WINDOW)
    OPTIONS.append("--no-context-shift")
    path = ROOT / "controls"
    path.mkdir()
    proof = scripted()
    dump(path / "scripted.json", proof)
    papers = list(pilot(ROOT))
    items = FIXTURES + [(pid, packet.prompt, "paper.txt", packet.text) for pid, _, packet in papers]
    rng = random.Random(771223)
    arms = ["MD", "DM"] * 6
    rng.shuffle(arms)
    order = ["DM", "MD"] + arms
    dump(
        path / "freeze.json",
        dict(
            seed=771223,
            order=order,
            options=OPTIONS,
            ids=[(p, q) for p, q, _ in papers],
            controls=FIXTURES,
            hashes={
                p.name: digest(p)
                for p in [
                    Path(__file__),
                    ROOT / "direct.txt",
                    ROOT / "hardware.json",
                    Path(__file__).with_name("qasper.py"),
                    ROOT / "evaluator.py",
                    ROOT / "qasper.tgz",
                ]
            },
        ),
    )
    valid = True
    for i, (item, pair) in enumerate(zip(items, order)):
        # Direct uses temperature 0 and a fixed ceiling. The ordinary Client
        # varies both by role. A successful lookup cannot establish parity.
        if i >= len(FIXTURES):
            dump(
                path / "stop.json",
                dict(reason="unequal generation settings", access_check=valid, before=item[0]),
            )
            return
        view, _ = preview(item)
        if view is None:
            dump(
                path / (item[0] + "-blocked.json"), dict(reason="unsupported task before dispatch")
            )
            if i != 1:
                valid = False
            continue
        for arm in pair:
            p = path / f"{item[0]}-{arm}"
            p.mkdir()
            with service(p, SMALL):
                assert read(p / "setup.json")["models"][0]["meta"]["n_ctx"] == WINDOW
                if arm == "M":
                    trace = client(p, item)
                    if initial(trace) != view or len(inputs(trace)) > CALLS:
                        valid = False
                    events = trace["events"]
                    if any(
                        e["kind"] == "receive" and e["data"]["identity"] != "match" for e in events
                    ):
                        valid = False
                    if i == 0 and not any(
                        e["kind"] == "workspace" and "Bay correction" in str(e["data"]["result"])
                        for e in events
                    ):
                        valid = False
                else:
                    start = time.monotonic()
                    try:
                        first = direct(p, item, view)
                    except (ValueError, RuntimeError, OSError) as exc:
                        first = dict(error=str(exc))
                        valid = False
                    dump(p / "first.json", dict(first, seconds=time.monotonic() - start))
                    if i == 0 and not any(
                        "Bay correction" in f.read_text() for f in p.glob("tool-*.json")
                    ):
                        valid = False
            print(p.name, valid, flush=True)


if __name__ == "__main__":
    run()
