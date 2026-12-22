"""Measure the local template cost of scripted project histories without generating."""

import json
from pathlib import Path
import sys
import time

from myrmia import project

from . import probe_transport as probe
from . import scripted_access as sim
from .paper_transport import OUTPUT, WINDOW, require

BASELINE = Path(__file__).resolve().parents[2] / "plans/allocation/scripted-access-results.json"
CORRECTED = BASELINE.with_name("role-errors-client.json")
MARGIN = 256
NAMES = ("client", "direct-full", "direct-short")


def histories(run, guard, commands, expected, client):
    obs = sim.inspect(run, False)
    checked = sim.inspect(guard, True)
    n = checked["delivered_to_server"] + bool(checked["stops"])
    require(n > 0 and not obs["stops"], "Missing sends")
    require([r["proposed"] for r in guard["requests"][:n]] == run["sent"][:n], "Changed prefix")
    sent = checked["delivered_to_server"]
    require(checked["stops"] or sent == len(run["sent"]), "Incomplete guard")
    guarded = sim.results(guard) if client else guard["tools"]
    require(guarded == expected[: max(0, sent - client)], "Guarded operations changed")
    replies = (
        ([sim.DRAFT] if client else [])
        + commands
        + [sim.ANSWER]
        + ([sim.APPROVE] if client else [])
    )
    for capture in (run, guard):
        for i, request in enumerate(capture["requests"][: len(capture["sent"])]):
            message = request["simulated_reply"]["choices"][0]["message"]
            require(
                message == dict(role="assistant", content=replies[i]), "Wrong scripted response"
            )
    results = sim.results(run) if client else run["tools"]
    require(results == expected and all(obs["next_result_visible"]), "Changed operations")
    calls = run["sent"]
    require(len(calls) == 6 + 2 * client, "Wrong call count")
    if client:
        yield "planner", calls[0], calls[0]["messages"]
        calls = calls[1:-1]
    prefix = cumulative = calls[0]["messages"]
    for i, call in enumerate(calls):
        actual = call["messages"]
        if i:
            command = commands[i - 1]
            pair = [
                dict(role="assistant", content=command),
                dict(
                    role="user",
                    content=sim.result_message(expected[i - 1], client),
                ),
            ]
            require(actual[-2:] == pair, "Wrong result")
            cumulative = cumulative + pair
        require(
            len(prefix) <= len(actual) <= len(cumulative)
            and actual[: len(prefix)] == prefix
            and actual[len(prefix) :] == cumulative[len(cumulative) - len(actual) + len(prefix) :]
            and (len(actual) - len(prefix)) % 2 == 0,
            "Unmatched history",
        )
        yield f"writer-{i}", call, cumulative
    if client:
        last = run["sent"][-1]
        require(
            "Missing file 0 bytes [0,1024)." in last["messages"][-1]["content"], "Checker changed"
        )
        yield "checker", last, last["messages"]


def inputs(archive, folder, freeze):
    def read(name):
        return json.loads((archive / f"{name}.json").read_text())

    reference = json.loads(BASELINE.read_text())["paths"]
    corrected = json.loads(CORRECTED.read_text())
    require(set(corrected) == {k for k in reference if k.startswith("client-")}, "Client controls")
    reference.update(corrected)
    base = read("client-observe")
    short, sample = sim.view(base["sent"][0])
    full, writer = sim.view(base["sent"][1])
    require((short, full) == (project.SHORT, project.HELP), "Help changed")
    for data, size in ((sample, 593), (writer, 618)):
        page = data["samples"][0]
        require(
            page["start"] == 0 and page["next"] == size and page["text"] == sim.LOG[:size],
            "Sample changed",
        )
    expected = sim.results(base)
    with sim.TemporaryDirectory() as tmp:
        space = sim.Workspace(Path(tmp) / "files")
        require(expected == [space.execute(c) for c in sim.TOOLS], "Tool output changed")
    spaced = ["MYRMIA " + json.dumps(json.loads(c[7:])) for c in sim.TOOLS]
    for suffix, commands in (("", sim.TOOLS), ("-spaced", spaced)):
        for name in NAMES:
            key = name + suffix
            if suffix:
                path = folder / (key + ".json")
                if freeze:
                    data = (
                        sim.autonomous(commands, False)
                        if name == "client"
                        else sim.direct(
                            commands, full if name == "direct-full" else short, sample, False
                        )
                    )
                    probe.save(path, data)
                run = json.loads(path.read_text())
                require(
                    run["sent"][: 1 + int(name == "client")]
                    == read(name + "-observe")["sent"][: 1 + int(name == "client")],
                    "Initial prompts changed",
                )
            else:
                run = read(name + "-observe")
            guard = read(key + "-guard")
            cases = list(histories(run, guard, commands, expected, name == "client"))
            require(sim.inspect(guard, True) == reference[key + "-guard"], "Guard baseline changed")
            if not suffix:
                require(
                    sim.inspect(run, False) == reference[key + "-observe"],
                    "Observation baseline changed",
                )
            for role, call, complete in cases:
                yield key, role, call, complete


def measure(rpc, messages):
    prompt = rpc("/apply-template", dict(messages=messages))["prompt"]
    require(isinstance(prompt, str) and prompt.strip(), "Invalid template")
    offset = 0
    for message in messages:
        content = message["content"]
        start = prompt.find(content, offset)
        require(content and start >= offset, "Template lost message content")
        offset = start + len(content)
    tokens = rpc("/tokenize", dict(content=prompt, add_special=False, parse_special=True))["tokens"]
    require(
        isinstance(tokens, list) and tokens and all(type(t) is int and t >= 0 for t in tokens),
        "Invalid token list",
    )
    room = WINDOW - len(tokens) - 1 - MARGIN
    return dict(
        tokens=len(tokens),
        headroom=room,
        fits=room >= OUTPUT,
        correction=sim.LOG[-46:] in prompt,
    )


def manifest(archive, folder):
    frozen = probe.manifest()
    del frozen["messages"]
    for path in (
        BASELINE,
        CORRECTED,
        Path(__file__),
        Path(sim.__file__),
        Path("plans/allocation/project-token-fit.md"),
    ):
        frozen["scripts"][path.name] = probe.sha(path)
    frozen["inputs"] = {
        p.name: probe.sha(p)
        for p in [
            *(
                archive / f"{name}-{suffix}.json"
                for name in NAMES
                for suffix in ("observe", "guard", "spaced-guard")
            ),
            *(folder / f"{name}-spaced.json" for name in NAMES),
        ]
    }
    return frozen


def run(folder, archive):
    deadline = time.monotonic() + 600
    require(
        manifest(archive, folder) == json.loads((folder / "freeze.json").read_text()),
        "Changed freeze",
    )
    cases = list(inputs(archive, folder, False))
    require(len(cases) == 40, "Missing cases")
    rows = []
    with probe.service(folder, deadline) as (rpc, log):
        props = json.loads((folder / "props.json").read_text())
        require(
            props["model_alias"] == str(probe.MODEL)
            and props["total_slots"] == 1
            and props["default_generation_settings"]["n_ctx"] == WINDOW,
            "Wrong service",
        )
        for key, role, call, complete in cases:
            rows.append(
                dict(
                    path=key,
                    role=role,
                    original_ceiling=call["max_tokens"],
                    observed=measure(rpc, call["messages"]),
                    cumulative=measure(rpc, complete),
                )
            )
    data = log.read_text(errors="replace")
    require(
        "listening on" in data
        and "launch_slot" not in data
        and "release:" not in data
        and time.monotonic() < deadline,
        "Unexpected generation or timeout",
    )
    probe.save(
        folder / "counts.json", dict(margin=MARGIN, bos=1, output=OUTPUT, window=WINDOW, rows=rows)
    )


def main(action, archive, folder):
    folder, archive = Path(folder), Path(archive)
    if action == "freeze":
        folder.mkdir(mode=0o700)
        list(inputs(archive, folder, True))
        probe.save(folder / "freeze.json", manifest(archive, folder))
    elif action == "run":
        with (folder / "attempt").open("x"):
            try:
                run(folder, archive)
            except BaseException as exc:
                probe.save(folder / "stop.json", dict(reason=str(exc)))
                raise
    else:
        raise ValueError("Expected freeze or run")


if __name__ == "__main__":
    main(*sys.argv[1:])
