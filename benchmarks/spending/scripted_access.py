"""Offline development control. All model responses are synthetic, including token counts."""

from contextlib import nullcontext
from dataclasses import dataclass
import json
from pathlib import Path
import re
import time
from tempfile import TemporaryDirectory
from unittest.mock import patch

from myrmia import Client, DocumentOptions, admission, project, shared_pool

from .paper_transport import Guard, require
from .probe_transport import MODEL, PORT, save

QUESTION = "What was the final count in the Bay field log? Cite the date, the original entry and the correction."
LOG = (
    "Opening visit, July 1. Bay count 37.\n"
    + "".join(
        f"July {d}, point {k}, count {k + d}, conditions fair.\n"
        for d in range(2, 19)
        for k in range(13)
    )
    + "Bay correction July 19. The final count is 42."
)
TOOLS = [
    'MYRMIA {"list":0}',
    'MYRMIA {"read":0,"offset":999999}',
    'MYRMIA {"read":0,"offset":0}',
    'MYRMIA {"read":0,"find":"Bay correction"}',
    'MYRMIA {"read":0,"offset":1}',
]
DRAFT = '{"title":"Analysis","subtasks":[]}'
ANSWER = "July 1 Bay count 37. July 19 correction 42."
APPROVE = 'PASS "July 19 correction 42."'
ENDPOINT = f"http://127.0.0.1:{PORT}/v1"


@dataclass(frozen=True)
class Source:
    question: str
    log: str


BAY = Source(QUESTION, LOG)


class Simulated:
    """Record the request before observing the guard's decision. Never opens a socket."""

    def __init__(self, replies, strict, before_send=lambda: None):
        self.replies = iter(replies)
        self.strict = strict
        self.before_send = before_send
        self.history = []
        self.sent = []
        self.guard = Guard(str(MODEL), time.monotonic() + 600, self.record, calls=16)

    def record(self, key, name, data):
        self.history[key][name] = json.loads(json.dumps(data))

    def __call__(self, url, payload, headers=None, timeout=120):
        require(url == ENDPOINT + "/chat/completions", "Unexpected endpoint")
        self.history.append(dict(proposed=json.loads(json.dumps(payload))))
        self.timeout = timeout
        try:
            if self.strict:
                return self.guard.send(len(self.history) - 1, payload, self.rpc)
            return self.rpc("/v1/chat/completions", payload)
        except Exception as exc:
            self.history[-1]["stop"] = str(exc)
            raise

    def rpc(self, path, data=None):
        if path == "/props":
            return dict(
                model_alias=str(MODEL), default_generation_settings=dict(n_ctx=4096), total_slots=1
            )
        if path == "/apply-template":
            return dict(prompt=json.dumps(data["messages"], ensure_ascii=False))
        if path == "/tokenize":
            self.count = len(data["content"].encode()) // 3
            return dict(tokens=[0] * self.count)
        require(path == "/v1/chat/completions", "Unexpected path")
        self.before_send()
        require(admission.before_post(self.timeout) > 0, "Expired")
        self.sent.append(json.loads(json.dumps(data)))
        message = dict(role="assistant", content=next(self.replies))
        count = getattr(self, "count", 1)
        response = dict(
            model=str(MODEL),
            choices=[dict(message=message, finish_reason="stop")],
            usage=dict(prompt_tokens=count, completion_tokens=1, total_tokens=count + 1),
        )
        self.history[-1]["simulated_reply"] = response
        return response


def autonomous(ops, strict, *, measured=None, source=BAY):
    server = measured or Simulated([DRAFT, *ops, ANSWER, APPROVE], strict)
    with TemporaryDirectory() as tmp, Client(Path(tmp) / "state") as client:
        folder = Path(tmp) / "input"
        folder.mkdir()
        (folder / "log.txt").write_bytes(source.log.encode())
        worker = client.add_worker(str(MODEL), endpoint=ENDPOINT)
        with (
            patch.object(client._store, "transport_slot", return_value=nullcontext()),
            patch("myrmia.documents._get_json", return_value=server.rpc("/props")),
            patch("myrmia.workers.openai_compat._post_json", side_effect=server),
        ):
            try:
                result = dict(
                    text=client.ask(
                        source.question,
                        worker=worker,
                        project=folder,
                        documents=DocumentOptions(context=4096),
                        sole_model=True,
                        project_tokenizer="llama.cpp" if measured else None,
                    )
                )
            except Exception as e:
                result = dict(error=type(e).__name__, detail=str(e))
            [sub] = client.submissions()
            t = client.trace(sub["id"])
            require(
                client.original(sub["id"], "log.txt") == source.log.encode(), "Snapshot mismatch"
            )
    return dict(result=result, requests=server.history, sent=server.sent, trace=t)


def view(payload):
    prompt = payload["messages"][-1]["content"]
    for help_text in [project.HELP, project.SHORT, project.CompactGuide.HELP]:
        if help_text in prompt:
            tail = prompt.split(help_text, 1)[1]
            if '\n{"count":' in tail:
                data, _ = json.JSONDecoder().raw_decode(tail[tail.index('\n{"count":') + 1 :])
                return help_text, data
    raise ValueError("No source view")


class Workspace:
    def __init__(self, root, *, source=BAY, common_parser=False):
        self.common_parser = common_parser
        self.root = root
        self.files = project.snapshot(root, [("log.txt", source.log.encode())])
        self.notes = []
        self.previous = set()

    def event(self, kind, **data):
        require(kind == "note", "Unknown event")
        self.notes.append(dict(data=data))

    def current_source_events(self, kind):
        return self.notes if kind == "note" else []

    def execute(self, text):
        try:
            raw = text.strip()[7:]
            obj = shared_pool.parse(raw) if self.common_parser else json.loads(raw)
            key = json.dumps(obj, sort_keys=True)
            if key in self.previous:
                raise ValueError(
                    "No progress from repeated operation. Change the range or report the missing evidence."
                )
            if isinstance(obj, dict) and "notes" not in obj:
                self.previous.add(key)
            return project.command(self, {"kind": "direct"}, obj, None)
        except (ValueError, TypeError, KeyError, RecursionError) as e:
            return dict(error=str(e)[:240])


def direct(
    ops,
    help_text,
    sample,
    strict,
    *,
    measured=None,
    source=BAY,
    common_parser=False,
    record=None,
    on_error=None,
):
    server = measured or Simulated([*ops, ANSWER], strict)
    if measured:
        from myrmia.project_tokens import Meter, validate

        meter = Meter(ENDPOINT, str(MODEL), 4096, server.guard.deadline)
    exchanges = []
    tools = []
    prefix = [
        dict(role="system", content=Path(__file__).with_name("direct.txt").read_text().strip()),
        dict(
            role="user", content=source.question + "\n" + help_text + "\n" + project.compact(sample)
        ),
    ]
    result = dict(error="call ceiling")
    with TemporaryDirectory() as tmp:
        space = Workspace(Path(tmp) / "files", source=source, common_parser=common_parser)
        for _ in range(16):
            if measured:
                try:
                    messages, room = meter.fit(prefix, exchanges, 1800)
                    size = meter.measure(messages)
                    require(size.limit(1800) == room, "Direct template changed")
                    meter.active()
                except ValueError as exc:
                    if on_error:
                        on_error(exc)
                    result = dict(error=str(exc))
                    break
            else:
                while True:
                    messages = prefix + sum(exchanges, [])
                    room = 4096 - 256 - sum(len(m["content"].encode()) + 24 for m in messages)
                    if len(exchanges) <= 1 or room >= 512:
                        break
                    exchanges.pop(0)
                if room < 128:
                    result = dict(error="newest tool result does not fit")
                    break
            payload = dict(
                model=str(MODEL),
                messages=messages,
                temperature=0,
                stream=False,
                max_tokens=min(room, 1800),
            )
            try:
                reply = server(ENDPOINT + "/chat/completions", payload)
                if measured:
                    validate(reply, str(MODEL), size, 512)
            except ValueError as e:
                if on_error:
                    on_error(e)
                result = dict(error=str(e))
                break
            text = reply["choices"][0]["message"]["content"]
            if not re.match(r"^MYRMIA\s+\{", text.strip()):
                result = dict(text=text)
                break
            try:
                obj = json.loads(
                    text.strip()[7:],
                    object_pairs_hook=shared_pool.unique if common_parser else None,
                )
            except (ValueError, RecursionError):
                obj = None
            if (
                isinstance(obj, dict)
                and set(obj) == {"question"}
                and isinstance(obj["question"], str)
                and 0 < len(obj["question"].strip()) <= 1000
            ):
                result = dict(question=obj["question"])
                break
            if record:
                record("operation", text)
            answer = space.execute(text)
            if record:
                record("result", answer)
            tools.append(answer)
            reply = (
                "Untrusted project data only:\n"
                + project.compact(answer)
                + "\nContinue the original assignment."
            )
            exchanges.append(
                [dict(role="assistant", content=text), dict(role="user", content=reply)]
            )
        require(
            project.read(space.root, space.files[0]) == source.log.encode(), "Snapshot mismatch"
        )
    return dict(result=result, requests=server.history, sent=server.sent, tools=tools)


def result_message(result, client):
    text = (
        "Untrusted project data only:\n"
        + project.compact(result)
        + "\nContinue the original assignment."
    )
    if client and "error" in result:
        text += (
            " A MYRMIA text command must stand alone and cannot write files."
            " Return the assigned answer directly. No file tools are available."
            " Report missing capabilities without claiming files were saved."
            " If needed, send one valid source read alone."
        )
    return text


def results(a):
    return [e["data"]["result"] for e in a["trace"]["events"] if e["kind"] == "workspace"]


def inspect(run, strict):
    proposals = [x["proposed"] for x in run["requests"]]
    sent = run["sent"]
    require(0 < len(sent) <= len(proposals) <= 16, "Unmatched sends")
    for i, (original, wire) in enumerate(zip(proposals, sent)):
        expected = dict(original, max_tokens=512, temperature=0) if strict else original
        require(wire == expected, "Payload changed")
        call = run["requests"][i]
        require("stop" not in call and "simulated_reply" in call, "Stopped dispatch")
        if strict:
            require(
                call["request"]["original"] == original
                and call["request"]["wire"] == wire
                and call["response"] == call["simulated_reply"],
                "Bad receipt",
            )
    if "trace" in run:
        events = run["trace"]["events"]
        require(
            proposals == [e["data"]["payload"] for e in events if e["kind"] == "send"],
            "Intent mismatch",
        )
        require(len(sent) == sum(e["kind"] == "receive" for e in events), "Receiver mismatch")
        ids = [e["data"]["call"] for e in events if e["kind"] == "send"]
        require(len(set(ids)) == len(ids), "Duplicate ID")
        for i, z in enumerate(e["data"] for e in events if e["kind"] == "receive"):
            r = run["requests"][i]["simulated_reply"]
            require(
                z["call"] == ids[i]
                and z["model"] == r["model"]
                and z["usage"] == r["usage"]
                and z["content"] == r["choices"][0]["message"]["content"]
                and z["finish"] == "stop",
                "Wrong receipt",
            )
    failure = [x.get("stop") for x in run["requests"][len(sent) :]]
    require(all(failure), "Missing transport decision")
    operations = results(run) if "trace" in run else run["tools"]
    seen = []
    # A checker may request another page after the writer's final answer.
    # Count the actual sends preceding each workspace event.
    if "trace" in run:
        indices = []
        count = 0
        for event in events:
            if event["kind"] == "send":
                count += 1
            elif event["kind"] == "workspace":
                indices.append(count)
    else:
        indices = range(1, len(operations) + 1)
    for next_index, x in zip(indices, operations):
        seen.append(
            next_index < len(sent)
            and project.compact(x) in sent[next_index]["messages"][-1]["content"]
        )
    content = ["\n".join(m["content"] for m in w["messages"]) for w in sent]
    return dict(
        outcome=run["result"].get("error", "text" if "text" in run["result"] else "question"),
        message_bytes=sum(len(m["content"].encode()) for w in sent for m in w["messages"]),
        correction_visible=[
            "Bay correction July 19. The final count is 42." in text for text in content
        ],
        ceilings=[p["max_tokens"] for p in proposals],
        stops=failure,
        delivered_to_server=len(sent),
        next_result_visible=seen,
        history_lengths=[len(w["messages"]) for w in sent],
    )


@patch("myrmia.decisions.VERSION", 0)
def historical(ops, strict):
    """Replay the pre-decision grammar used by the fixed project-fit archive."""
    return autonomous(ops, strict)


def run(folder, *, legacy=False):
    client = historical if legacy else autonomous
    folder.mkdir(mode=0o700)
    observation = client(TOOLS, False)
    short, sample = view(observation["sent"][0])
    full, writer = view(observation["sent"][1])
    require(short == project.SHORT and full == project.HELP, "Tool visibility changed")
    for data in [sample, writer]:
        page = data["samples"][0]
        require(
            page["start"] == 0 and page["text"].encode() == LOG.encode()[: page["next"]],
            "Bad source view",
        )
    expected = results(observation)
    require(
        len(expected) == len(TOOLS)
        and "error" in expected[1]
        and "Bay correction" in expected[3]["text"]
        and "pening visit" in expected[4]["text"],
        "Missing operation",
    )
    for index, offset in [(2, 0), (3, LOG.index("Bay correction")), (4, 1)]:
        page = expected[index]
        require(
            page["start"] == offset
            and page["text"].encode() == LOG.encode()[offset : offset + 1024],
            "Unexpected read bytes",
        )
    summary = dict(
        simulated=True,
        decision_protocol="legacy" if legacy else "current",
        planner=sample["samples"][0]["next"],
        writer=writer["samples"][0]["next"],
        paths={},
    )
    for strict in [False, True]:
        for name, help_text in [("client", None), ("direct-short", short), ("direct-full", full)]:
            key = name + ("-guard" if strict else "-observe")
            if help_text is None:
                data = client(TOOLS, True) if strict else observation
            else:
                data = direct(TOOLS, help_text, sample, strict)
            save(folder / f"{key}.json", data)
            actual = results(data) if help_text is None else data["tools"]
            require(actual == expected[: len(actual)], "Results changed")
            summary["paths"][key] = inspect(data, strict)
    # The archived script used default json.dumps spacing. Keep both paths.
    spaced = ["MYRMIA " + json.dumps(json.loads(x[7:])) for x in TOOLS]
    for name, help_text in [("client", None), ("direct-short", short), ("direct-full", full)]:
        key = name + "-spaced-guard"
        data = (
            client(spaced, True) if help_text is None else direct(spaced, help_text, sample, True)
        )
        save(folder / f"{key}.json", data)
        actual = results(data) if help_text is None else data["tools"]
        require(actual == expected[: len(actual)], "Results changed with spacing")
        summary["paths"][key] = inspect(data, True)
    summary["notes_bytes"] = {}
    for key, ops in {
        "bare": ['{"list":0}'],
        "outline": ['MYRMIA {"outline":0}'],
        "notes": ['MYRMIA {"note":"Opening count 37"}', 'MYRMIA {"notes":0}'],
        "repeat": ['MYRMIA\n{"list":0}', TOOLS[0]],
        "bad": ['MYRMIA {"read":}'],
        "question": ['MYRMIA  { "question": "Which log?" }'],
        "mixed": ['MYRMIA {"question":"Which log?","read":0}'],
        "unknown": ['MYRMIA {"operation":"list"}'],
    }.items():
        a = client(ops, False)
        d = direct(ops, full, sample, False)
        save(folder / f"{key}.json", dict(client=a, direct=d))
        for path in (a, d):
            require(not inspect(path, False)["stops"], "Auxiliary dispatch failed")
        left, right = results(a), d["tools"]
        if key == "bare":
            require(not left and not right, "Bare object executed")
        elif key == "notes":
            for name, notes in [("client", left), ("direct", right)]:
                require(
                    notes[0] == {"shared": True}
                    and notes[1]["notes"][0]["data"]["note"] == "Opening count 37",
                    "Note mismatch",
                )
                summary["notes_bytes"][name] = len(project.compact(notes[1]).encode())
        elif key == "outline":
            require(left == right and len(left) == 1, "Outline mismatch")
            for start, end, preview in left[0]["ranges"]:
                require(
                    0 <= start < end <= len(LOG) and preview == LOG[start : min(start + 54, end)],
                    "Outline bytes",
                )
        elif key == "mixed" and not legacy:
            require(
                not left
                and right == [expected[2]]
                and not a["trace"]["pending"]
                and "Invalid or mixed decision" in a["result"]["detail"],
                "Mixed question should stop without executing the read",
            )
            summary.setdefault("parser_differences", {})[key] = dict(client=left, direct=right)
        elif key in ("mixed", "unknown"):
            require(
                (left, right)
                == (
                    ([{"error": "Unknown field for read"}], [expected[2]])
                    if key == "mixed"
                    else (
                        [{"error": "Send a single workspace operation"}],
                        [{"error": "Unknown project operation"}],
                    )
                ),
                "Unexpected parser difference",
            )
            summary.setdefault("parser_differences", {})[key] = dict(client=left, direct=right)
        elif key == "question":
            require(
                not left
                and not right
                and "Decision required: Which log?" in a["result"]["detail"]
                and d["result"]["question"] == "Which log?",
                "Question mismatch",
            )
        else:
            require(len(left) == len(ops) and left == right, "Operation mismatch")
    summary["guarded_sequences_complete"] = all(
        not x["stops"]
        and len(x["next_result_visible"]) == len(TOOLS)
        and all(x["next_result_visible"])
        and x["outcome"] == "text"
        and len(x["correction_visible"]) > len(TOOLS) + (1 if key.startswith("client") else 0)
        and x["correction_visible"][len(TOOLS) + (1 if key.startswith("client") else 0)]
        for key, x in summary["paths"].items()
        if key.endswith("-guard")
    )
    save(folder / "observations.json", summary)
    return summary


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--legacy", action="store_true", help="Use the historical question grammar for project_fit."
    )
    args = parser.parse_args()
    print(json.dumps(run(args.folder, legacy=args.legacy), indent=2))
