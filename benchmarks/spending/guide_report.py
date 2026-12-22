"""Export the scripted guide observations once. Replay their public record offline."""

from collections import Counter
from pathlib import Path
import hashlib
import json
import sys

from . import compact_access as study, scripted_access as sim
from .checked_access import load, digest
from .paper_transport import require

ROOT = Path(__file__).resolve().parents[2] / "plans/allocation/compact-access-results"
FREEZE = "19bc48094071f80f7627f868abacd1683e016010e3aad07f12ee90f19006af50"
OBSERVATIONS = "5266895bf8aa5de4c35c0ffdf931a1779370bab0bc46733c2d682f74c48b93cf"
OPEN = '<script id="record" type="application/json">'
CLOSE = "</script>"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def parts(rendered, messages):
    """Keep service-added text exactly, without copying every message twice."""
    result = []
    for m in messages:
        before, found, rendered = rendered.partition(m["content"])
        require(found, "Template lost message")
        result.append(before)
    return result + [rendered]


def render(messages, wrappers):
    require(len(wrappers) == len(messages) + 1, "Template wrapper count")
    return "".join(w + m["content"] for w, m in zip(wrappers, messages)) + wrappers[-1]


def extract(folder, freeze):
    """Read existing private evidence. Never contact a model or modify a capture."""
    require(sha((folder / "freeze.json").read_bytes()) == FREEZE, "Unknown capture")
    results = load(folder / "results.json")
    log = (folder / "server.log").read_text()
    require(
        results["forwarded_chats"] == 0
        and all(word not in log for word in ("launch_slot", "release:", "/v1/chat/completions")),
        "Unexpected inference",
    )
    data = dict(
        question=freeze["question"],
        source=sim.LOG,
        freeze=FREEZE,
        server_log_sha256=sha((folder / "server.log").read_bytes()),
        forwarded_chats=0,
        messages={},
        templates={},
        paths={},
    )
    sample = None
    for spec in study.schedule():
        path = folder / spec.name
        case = load(path / "case.json")
        history = load(path / "history.json")
        measured = results["paths"][spec.name]
        require(case["requests"] == history, "History mismatch")
        summary, sample = study.check(case, spec, sample)
        require(summary == measured["summary"], "Outcome mismatch")
        trace = case.get("trace", {})
        events = trace.get("events", [])

        def rows(kind):
            return [e["data"] for e in events if e["kind"] == kind]

        sends = rows("send")
        ops = iter(sim.results(case) if spec.client else case["tools"])
        clock = dict(
            path_interval_s=None,
            tool_s=None,
            review_s=None,
            service_s=None,
            peak_memory_bytes=None,
            peak_disk_bytes=None,
            cache_hits=None,
        )
        if spec.client:
            clock.update(
                path_interval_s=events[-1]["ts"] - events[0]["ts"],
                service_s=sum(r["elapsed_s"] for r in rows("service")),
            )
            reviewer = [
                e["ts"]
                for e in events
                if e["kind"] in ("send", "receive") and e["data"]["role"]["kind"] == "verify"
            ]
            clock["review_s"] = reviewer[-1] - reviewer[0]
        requests = Counter()
        for n in range(1, measured["metadata"] + 1):
            requests[load(path / f"caller-{n}.json")["url"].rsplit("/", 1)[-1]] += 1
        record = dict(
            result=case["result"],
            calls=[],
            metadata=requests,
            accounting=dict(
                reserved=measured["reserved"],
                admitted=len(history),
                simulated_output=len(history),
                generated=0,
                unverified=0,
                dollars=0,
            ),
            timing=clock,
            case_sha256=sha((path / "case.json").read_bytes()),
        )
        if spec.client:
            record.update(
                options=trace["request"]["options"],
                assignment=rows("assignment")[0]["fields"],
                draft_fields=rows("draft")[0]["fields"],
                balance=trace["balance"],
            )
        for i, item in enumerate(history):
            r = item["request"]
            messages = r["wire"]["messages"]
            wrappers = parts(r["rendered"], messages)
            data["templates"][digest(wrappers)] = wrappers
            for m in messages:
                data["messages"][digest(m)] = m
            reply = item["response"]["choices"][0]["message"]["content"]
            row = dict(
                role=summary["roles"][i],
                hints=summary["hints"][i],
                messages=[digest(m) for m in messages],
                template=digest(wrappers),
                render_sha256=sha(r["rendered"].encode()),
                token_ids_sha256=digest(r["tokens"]),
                tokens=len(r["tokens"]),
                reserved=r["reserved"],
                reply=reply,
                usage=item["response"]["usage"],
                original={k: r["original"][k] for k in ("temperature", "max_tokens", "stream")},
                effective={k: r["wire"][k] for k in ("temperature", "max_tokens", "stream")},
            )
            if reply in spec.commands:
                row["operation_result"] = next(ops)
                if not spec.client:
                    pair = [load(path / f"direct-{2 * i + j}.json") for j in (1, 2)]
                    require(
                        [r["value"] for r in pair] == [reply, row["operation_result"]],
                        "Operation mismatch",
                    )
                    row["operation_interval_s"] = pair[1]["when"] - pair[0]["when"]
            if spec.client:
                s = sends[i]
                row.update(
                    actor={k: v for k, v in s["role"].items() if k != "model"},
                    balance=s["balance"],
                    lease=digest(s["reservation"]),
                    call=s["call"],
                    timeout_s=s["timeout_s"],
                    allotted_s=rows("allowance")[i]["seconds"],
                    booked=rows("allowance")[i]["service_class"],
                    measured=rows("service")[i]["service_class"],
                    service_s=rows("service")[i]["elapsed_s"],
                )
                for source in rows("source_read"):
                    if source["call"] == s["call"]:
                        row["discovery"] = [source["start"], source["end"]]
            record["calls"].append(row)
        if not spec.client:
            clock["tool_s"] = sum(c.get("operation_interval_s", 0) for c in record["calls"])
        data["paths"][spec.name] = record
    return data


def verify(data, freeze):
    require(
        data["question"] == freeze["question"]
        and digest(data["source"]) == freeze["source"]
        and data["freeze"] == FREEZE
        and data["forwarded_chats"] == 0,
        "Inputs changed",
    )
    require(list(data["paths"]) == freeze["order"], "Schedule changed")
    leases = set()
    totals = Counter()
    for spec in study.schedule():
        record = data["paths"][spec.name]
        expected = freeze["paths"][spec.name]
        rows = record["calls"]
        summary = expected["summary"]
        require(len(rows) == len(expected["rows"]) == summary["simulated_dispatches"], "Call count")
        require(
            record["result"] == dict(text=sim.ANSWER)
            if not spec.missing
            else record["result"]["error"] == "PromptError"
            and record["result"]["detail"].endswith(
                "verifier failed: Required source ranges did not fit and were not retrieved"
            ),
            "Unexpected outcome",
        )
        if spec.client:
            require(
                record["draft_fields"] is None
                and not record["assignment"]["subtasks"]
                and record["options"].get("project_guide", 0) == spec.version
                and record["balance"]["dispatched"] == record["balance"]["recorded"] == len(rows)
                and not record["balance"]["discrepancies"],
                "Wrong Client outcome",
            )
        operations = iter(
            study.expected_tools()
            + ([study.expected_tools()[2]] if spec.client and not spec.missing else [])
        )
        received = []
        for i, c in enumerate(rows):
            ms = [data["messages"][k] for k in c["messages"]]
            require(
                digest(ms) == expected["rows"][i]["messages"]
                and c["reply"] == expected["replies"][i]
                and c["role"] == summary["roles"][i],
                "Changed exchange",
            )
            text = render(ms, data["templates"][c["template"]])
            require(sha(text.encode()) == c["render_sha256"], "Rendered text changed")
            for source in received:
                require(
                    sim.result_message(source, spec.client)
                    in [m["content"] for m in ms if m["role"] == "user"],
                    "Tool response lost",
                )
            if "operation_result" in c:
                require(
                    c["reply"] in spec.commands and next(operations) == c["operation_result"],
                    "Wrong operation",
                )
                received.append(c["operation_result"])
            else:
                require(c["reply"] not in spec.commands, "Missing tool result")
                received = []
            if spec.client:
                require(
                    c["actor"]["kind"] == c["role"] and c["lease"] and c["lease"] not in leases,
                    "Lease or role",
                )
                leases.add(c["lease"])
                require(
                    c["balance"]["required"] == summary["required"][i], "Wrong reservation timing"
                )
                charged = summary["required"].index(0)
                require(
                    c.get("discovery") == (summary["discovery"] if i == charged else None),
                    "Wrong read credit",
                )
            cap = dict(draft=1800, direct=1800, solve=4096, verify=1024)[c["role"]]
            nt = c["tokens"]
            require(
                c["usage"] == dict(prompt_tokens=nt, completion_tokens=1, total_tokens=nt + 1)
                and c["reserved"] == nt + 641 <= 4096
                and c["original"]
                == dict(
                    max_tokens=min(cap, 4096 - 257 - nt),
                    temperature=0.2 if c["role"] in ("solve", "verify") else 0,
                    stream=False,
                )
                and c["effective"] == dict(max_tokens=512, temperature=0, stream=False),
                "Measured allowance changed",
            )
            totals.update(calls=1, inputs=nt, reserved=c["reserved"])
        require(next(operations, None) is None and not received, "Incomplete history")
        require(
            record["accounting"]
            == dict(
                reserved=sum(c["reserved"] for c in rows),
                admitted=len(rows),
                simulated_output=len(rows),
                generated=0,
                unverified=0,
                dollars=0,
            ),
            "Path accounting",
        )
        totals.update(
            metadata=sum(record["metadata"].values()),
            refused=int(spec.missing),
            returned=int(not spec.missing),
        )
    require(
        dict(totals)
        == dict(calls=92, inputs=94806, reserved=153778, metadata=800, refused=4, returned=8)
        and len(leases) == 68,
        "Batch totals",
    )
    require(digest(data) == OBSERVATIONS, "Observation changed")
    return dict(totals, leases=len(leases), generated=0)


def record():
    raw = (ROOT / "walkthrough.html").read_text()
    return json.loads(raw.split(OPEN, 1)[1].split(CLOSE, 1)[0])


def main(folder=None):
    require(sha((ROOT / "freeze.json").read_bytes()) == FREEZE, "Wrong freeze")
    freeze = load(ROOT / "freeze.json")
    if folder:
        data = extract(Path(folder), freeze)
        verify(data, freeze)
        # Write only a new file. The checked-in page serves as its own template.
        before, after = (ROOT / "walkthrough.html").read_text().split(OPEN)
        after = after.split(CLOSE, 1)[1]
        with Path("guide-copy.html").open("x") as out:
            out.write(
                before
                + OPEN
                + json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
                + CLOSE
                + after
            )
    else:
        print(json.dumps(verify(record(), freeze), indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:])
