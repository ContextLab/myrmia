"""New scripted copies with measured project histories. No real inference."""

from contextlib import contextmanager
import json
from pathlib import Path
import sys
from unittest.mock import patch

from myrmia import project, project_tokens
from . import scripted_access as sim
from .paper_transport import require
from .probe_transport import save


class TestServer(sim.Simulated):
    def rpc(self, path, data=None):
        if path == "/tokenize":
            require(
                data.get("add_special") is False and data.get("parse_special") is True,
                "Token flags",
            )
        if path == "/apply-template":
            return dict(
                prompt="".join(m["role"] + "\n" + m["content"] + "\n" for m in data["messages"])
            )
        return super().rpc(path, data)

    def __call__(self, url, payload, headers=None, timeout=120):
        require(not headers or set(headers) <= {"Content-Type"}, "Credential headers")
        for path in ("/apply-template", "/tokenize"):
            if url == sim.ENDPOINT[:-3] + path:
                return self.rpc(path, payload)
        return super().__call__(url, payload, headers, timeout)


@contextmanager
def metadata(server):
    def props(url, headers=None, timeout=0):
        require(
            url == sim.ENDPOINT[:-3] + "/props" and not headers and timeout > 0,
            "Wrong metadata endpoint",
        )
        return server.rpc("/props")

    with (
        patch("myrmia.workers.openai_compat._get_json", side_effect=props),
        patch("myrmia.workers.openai_compat._post_json", side_effect=server),
    ):
        yield


def client(commands, reopen=True):
    reads = [commands[2]] if reopen else []
    server = TestServer([sim.DRAFT, *commands, sim.ANSWER, *reads, sim.APPROVE], True)
    with metadata(server):
        return sim.autonomous(commands, True, measured=server)


def verify(case, commands, expected, *, is_client, missing=False, compact=False):
    observation = sim.inspect(case, True)
    require(not observation["stops"] and all(observation["next_result_visible"]), "Unsent exchange")
    sends = case["sent"]
    if is_client:
        events = case["trace"]["events"]
        intents = [e["data"] for e in events if e["kind"] == "send"]
        roles = ["draft"] + ["solve"] * 6 + ["verify"] * (1 if missing else 2)
        require(
            [e["role"]["kind"] for e in intents] == roles
            and case["trace"]["balance"]["discrepancies"] == [],
            "Changed roles or charges",
        )
        require(
            sim.results(case) == expected + ([] if missing else [expected[2]]),
            "Wrong Client operations",
        )
        short, sample = sim.view(sends[0])
        full, writer = sim.view(sends[1])
        guide = project.CompactGuide if compact else project
        require(short == guide.SHORT and full == guide.HELP, "Wrong help")
        planner, author, gap = (385, 1124, 537) if compact else (593, 618, 0)
        checker, reviewed = sim.view(sends[7])
        require(checker == guide.SHORT, "Checker guide changed")
        raw = sim.LOG.encode()
        for page, length in ((sample, planner), (writer, author), (reviewed, gap)):
            samples = (
                [dict(id=0, start=0, text=raw[:length].decode(), next=length)] if length else []
            )
            require(
                page
                == dict(
                    count=1, files=[[0, "log.txt", len(raw), "text"]], next=None, samples=samples
                ),
                "Wrong source sample",
            )
        require(
            f"Missing file 0 bytes [{gap},1024)." in sends[7]["messages"][-1]["content"],
            "Missing range changed",
        )
        caps = [1800] + [4096] * 6 + [1024] * (1 if missing else 2)
        for e, r, cap in zip(intents, case["requests"], caps):
            size = project_tokens.Size(4096, len(r["request"]["tokens"]))
            require(
                vars(size) == e["project_size"] and size.limit(cap) == e["payload"]["max_tokens"],
                "Wrong Client measurement",
            )
        writer_calls = sends[1:7]
    else:
        require(len(sends) == 6 and case["tools"] == expected, "Wrong Direct operations")
        for r in case["requests"]:
            require(
                project_tokens.Size(4096, len(r["request"]["tokens"])).limit(1800)
                == r["proposed"]["max_tokens"],
                "Wrong Direct measurement",
            )
        writer_calls = sends
    history = writer_calls[0]["messages"]
    for i, (command, result) in enumerate(zip(commands, expected)):
        pair = [
            dict(role="assistant", content=command),
            dict(
                role="user",
                content=sim.result_message(result, is_client),
            ),
        ]
        history = history + pair
        require(writer_calls[i + 1]["messages"] == history, "History changed")
        if is_client and not missing and i == 2:
            require(
                sends[-1]["messages"] == sends[-2]["messages"] + pair, "Checker did not reopen page"
            )
    require(sim.LOG[-46:] in str(history), "Correction lost")
    if missing:
        require(
            case["result"].get("error") == "PromptError"
            and "Required source ranges did not fit and were not retrieved"
            in case["result"]["detail"],
            "Wrong negative outcome",
        )
    else:
        require(case["result"] == dict(text=sim.ANSWER), "Wrong scripted outcome")
    return observation


def run(folder):
    folder.mkdir(mode=0o700)
    spaced = ["MYRMIA " + json.dumps(json.loads(c[7:])) for c in sim.TOOLS]
    summary = {}
    with sim.TemporaryDirectory() as tmp:
        space = sim.Workspace(Path(tmp) / "files")
        expected = [space.execute(c) for c in sim.TOOLS]
    for suffix, commands in (("", sim.TOOLS), ("-spaced", spaced)):
        data = client(commands)
        save(folder / ("client" + suffix + ".json"), data)
        short, sample = sim.view(data["sent"][0])
        full, _ = sim.view(data["sent"][1])
        cases = {"client": data}
        for key, help_text in (("direct-full", full), ("direct-short", short)):
            server = TestServer([*commands, sim.ANSWER], True)
            with metadata(server):
                direct = sim.direct(commands, help_text, sample, True, measured=server)
            save(folder / (key + suffix + ".json"), direct)
            cases[key] = direct
        for name, case in cases.items():
            summary[name + suffix] = verify(case, commands, expected, is_client=name == "client")
    no_read = client(sim.TOOLS, False)
    save(folder / "missing.json", no_read)
    summary["missing"] = verify(no_read, sim.TOOLS, expected, is_client=True, missing=True)
    save(folder / "observations.json", summary)
    return summary


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
