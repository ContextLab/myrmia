"""Design a single-page app around independently testable JavaScript functions."""

from html.parser import HTMLParser
from pathlib import Path
import hashlib
import json
import re

SYSTEM = """You plan work for offline HTML applications. Do not build the page.
One integration worker owns ALL markup, CSS, DOM, UI state, drawing, live playback and event handlers.
Identify the difficult computation(s) you can take off that worker's plate. For a small app
that needs no complex computation, use an empty functions list. Otherwise design 1 to 3
independent, reusable JS functions for specialist workers, each with explicit argument names,
types, units, return shape, a boundary case and required algorithms. Examples are geometry,
state transitions, simulations, sample synthesis, a byte encoder, filtering or aggregation.
Each must run synchronously with only its parameters, no DOM, no timers, no external libraries
or other worker functions. Prefer one or two substantive functions. Never split out tiny helpers.
Use pure numeric computation for sample or graphics generation. Use Float32Array per channel
when producing samples for a Web Audio buffer. Specify synchronous return values,
no asynchronous rendering or promises. These functions are available globally before the page code.
Specify one coherent data model shared by every worker. Preserve the user's exact requirements.
Choose a single author if the work is mostly layout, basic arithmetic or tightly coupled UI.
The functions list is binding. For one author return an empty list.
Write a reason that matches the final list of assignments. For geometry, require consistent length units,
viewport fitting based on data bounds, diminishing perspective and a usable initial view.
Specify a first-paint composition and how to tell the primary visual is working.
Propose concise concrete black-box browser probes with expected observations, including one
edge case and a sequence that could reveal stale or inconsistent state. Never invent requirements.
Respond with only JSON using this exact schema:
{"reason":"why divide or keep one author, within 35 words",
"design":"initial composition, sizing and meaningful first state, within 70 words",
"functions":[{"signature":"example(arg, count)","contract":"precise behavior and data types"}],
"checks":"test actions and expected observations within 100 words"}
No prose, code, HTML, tool calls, keys or commands outside the schema."""

_IDENTIFIER = r"[A-Za-z_$][A-Za-z0-9_$]{0,47}"
_SIGNATURE = re.compile(
    rf"({_IDENTIFIER})\s*\(\s*((?:{_IDENTIFIER}(?:\s*,\s*{_IDENTIFIER})*)?)\s*\)"
)
MODULE = "function.js"
_RESERVED = set(
    """arguments eval abstract await boolean break byte case catch char class const
continue debugger default delete do double else enum export extends false final finally float for
function goto if implements import in instanceof int interface let long native new null package
private protected public return short static super switch synchronized this throw throws transient
true try typeof var void volatile while with yield""".split()
)


# Browser globals can coerce data, navigate the page, or make a function unreachable.
_GLOBALS = set(
    """constructor prototype location window document top parent self opener name status
    history navigator event frames screen length closed console performance customElements
    fetch alert prompt confirm open close postMessage localStorage sessionStorage
    globalThis undefined NaN Infinity JSON Math Object Array String Number Date Promise
    setTimeout setInterval requestAnimationFrame addEventListener removeEventListener""".split()
)


def data_context(layout):
    if "data" not in layout:
        return ""
    names = ", ".join("window." + n for n in layout["data"]["names"])
    return (
        "\nMyrmia supplies JSON data before page code runs: "
        + names
        + ". The page should use this data directly without embedding or redefining it. "
        "Pass data to standalone functions as arguments."
    )


def context(task):
    goal = task["goal"]
    if task["check_spec"] != goal:
        goal += "\nAcceptance criteria: " + task["check_spec"]
    return goal + data_context(json.loads(task.get("page_plan") or "{}"))


def parse(text, data_names=()):
    """Accept descriptions only. The caller owns the tree, filenames and checks."""
    draft = json.loads(re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text, flags=re.I))
    if (
        not isinstance(draft, dict)
        or not {"functions", "checks"}
        <= draft.keys()
        <= {"functions", "checks", "reason", "design"}
        or any(
            not isinstance(draft.get(key, ""), str) or len(draft.get(key, "")) > limit
            for key, limit in (("reason", 500), ("design", 900))
        )
    ):
        raise ValueError("Expected functions and checks")
    parts, checks = draft["functions"], draft["checks"]
    if (
        not isinstance(parts, list)
        or len(parts) > 3
        or not isinstance(checks, str)
        or len(checks) > 1400
    ):
        raise ValueError("Oversized page plan")
    names = set(data_names) | _GLOBALS
    for part in parts:
        if (
            not isinstance(part, dict)
            or set(part) != {"signature", "contract"}
            or not all(isinstance(v, str) and v.strip() for v in part.values())
        ):
            raise ValueError("Invalid function description")
        sig = part["signature"].strip()
        match = _SIGNATURE.fullmatch(sig) if len(sig) <= 220 else None
        if not match or match[1] in names or len(part["contract"]) > 2000:
            raise ValueError("Invalid function signature or contract")
        args = [arg.strip() for arg in match[2].split(",")] if match[2] else []
        if _RESERVED.intersection([match[1], *args]) or len(set(args)) != len(args):
            raise ValueError("Invalid JavaScript names")
        names.add(match[1])
        part["signature"] = sig
    return draft


def install(store, task, draft):
    """Replace the pending plan atomically and expose independent work to the scheduler."""

    from .resources import minimum

    tid, rid = task["id"], task["run_id"]
    run = store.get_run(rid)
    floor = minimum(parts=len(draft["functions"]), browser=True)
    available = None if run["max_calls"] is None else run["max_calls"] - run["calls_reserved"]
    if available is not None and floor > available:
        raise ValueError("Page plan cannot fit with integration and browser review")
    store.log_event(rid, tid, "page_allocation", dict(minimum=floor, remaining=available))
    for i, part in enumerate(draft["functions"]):
        sig = part["signature"]
        key = f"function-{i + 1}"
        ws = Path(task["workspace"]).with_name(key)
        ws.mkdir(exist_ok=True)
        store.create_task(
            rid,
            sig,
            (
                f"Write exactly one standalone JavaScript function declaration: function {sig} {{ ... }}. "
                "Return only the function, with any helpers nested inside. No import, export, DOM, global state, HTML or test calls. "
                "Use synchronous JavaScript only. No Promises, timers, DOM or audio contexts. Respect the exact argument order and return shape.\n"
                + part["contract"]
                + "\n\nApplication context only (do not build the page):\n"
                + context(task)
            ),
            parent_id=tid,
            task_id=f"{rid}:{key}",
            worker_id=task["worker_id"],
            workspace=str(ws),
            reply_name=MODULE,
            check_spec="Review only the assigned function as source. Trace one normal case and one edge case mentally. Check the contract, types, units and boundaries. For geometry compare two separated points at equal depth and one displaced in depth. Reject mixed scale factors and implausible screen displacement. Do not require a working page or executed tests.",
        )
    draft.setdefault("decision", "split" if draft["functions"] else "single")
    previous = json.loads(task["page_plan"])
    if "data" in previous:
        draft["data"] = previous["data"]
    store.set_page_plan(tid, draft)
    store.log_event(rid, tid, "page_plan", draft)


def function_source(text, signature):
    code = re.sub(r"^\s*```(?:javascript|js)?\s*|\s*```\s*$", "", text, flags=re.I).strip()
    match = re.match(r"function\s+(" + _IDENTIFIER + r"\s*\([^)]*\))\s*\{", code)
    if (
        not match
        or re.sub(r"\s", "", match[1]) != re.sub(r"\s", "", signature)
        or not code.rstrip(";").rstrip().endswith("}")
        or "</script" in code.lower()
        or len(code.encode()) > 24000
    ):
        raise ValueError(f"Return only function {signature} with exactly these parameters")
    if re.search(
        r"\b(?:Promise\s*[.(]|new\s+(?:Offline)?AudioContext\s*\(|(?:document|window)\s*\.)", code
    ):
        raise ValueError(
            "Use only synchronous computation on parameters, without browser or audio contexts or promises."
        )
    return code


def encode_data(values):
    """Serialize a caller-supplied JSON object without accepting JavaScript."""
    if (
        not isinstance(values, dict)
        or not 1 <= len(values) <= 16
        or not all(
            isinstance(key, str)
            and re.fullmatch(_IDENTIFIER, key)
            and not key.startswith("_")
            and key not in _GLOBALS | _RESERVED
            and not key.startswith("on")
            for key in values
        )
    ):
        raise ValueError(
            "Supply up to 16 distinct JavaScript variable names, avoiding browser globals and names starting with _ or on"
        )
    try:
        encoded = json.dumps(values, allow_nan=False, separators=(",", ":")).encode()
    except (ValueError, TypeError, RecursionError) as exc:
        raise ValueError("Page data must contain finite JSON values") from exc
    if len(encoded) > 8_000_000:
        raise ValueError("Page data exceeds 8 MB")
    return encoded


def data_script(root, task, layout):
    spec = layout.get("data")
    if not spec:
        return ""
    path = Path(root, "inputs", task["id"], "page-data.json")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != spec["sha256"]:
        raise ValueError("Page data changed after submission")
    # The payload is a quoted JSON string, including for objects with __proto__ keys.
    encoded = json.dumps(data.decode("ascii")).replace("<", "\\u003c")
    return (
        "<script data-myrmia-input>for(const [k,v] of Object.entries(JSON.parse("
        + encoded
        + "))) {if(k in window) throw new Error('Page data conflicts with window.'+k);"
        + "Object.defineProperty(window,k,{value:v,enumerable:true})}</script>\n"
    )


def composition(plan):
    return (
        "\nFirst paint matters. Establish a clear visual hierarchy with one dominant, "
        "well-framed working visual, accessible controls, readable labels and consistent "
        "spacing. Initialize state and canvases before rendering. Redraw from the same "
        "state on reset, resize and edits. Preserve the precision of source data. "
        "Treat the following design suggestions as subordinate to the brief.\n"
        + plan.get("design", "")
    )


def instructions(plan):
    return (
        "\nMyrmia supplies these completed global functions before your scripts. "
        "CALL them directly as written. Do not redefine, import, copy or stub them. "
        "Implement all remaining behavior, controls, graphics and styling. "
        "Use the same computation for live output and downloads. Do not implement a second version. "
        "For narrow screens size flexible grids to fit 360 CSS pixels. Use minmax(0,1fr), "
        "min-width:0 and responsive spacing where appropriate. Do not hide overflow to fake a fit. "
        "Bound rendering loops by visible data and screen resolution. Never iterate a dense grid "
        "over a whole domain to plot a small region. Draw only when needed. "
        "Keep the implementation concise without omitting features.\n"
        + (
            "For audio, copy Float32Array channels into an AudioBuffer. Connect, stop and disconnect the source node, never the buffer. Use ONE playback path. Render the initial display from computed samples even before creating AudioContext. Stop every looping source. Drive playback, display and file from the same data.\n"
            if re.search(r"\b(?:audio|samples|wav)\b", str(plan["functions"]), re.I)
            else ""
        )
        + "\n".join(p["signature"] + " — " + p["contract"] for p in plan["functions"])
    )


def sources(store, task, plan):
    """Use the actual reviewed receipts, even after workspace changes or a restart."""
    events = store.list_events(task["run_id"], limit=-1)
    published = {
        e["task_id"]: json.loads(e["detail"])["attempt"]
        for e in events
        if e["type"] == "artifact_published"
    }
    modules = []
    for i, spec in enumerate(plan["functions"], 1):
        child = f"{task['run_id']}:function-{i}"
        receipt = store.get_receipt(published[child])
        modules.append(function_source(receipt, spec["signature"]))
    return modules


_BLOCK = re.compile(r"<script data-myrmia-functions>\n.*?\n</script>\n", re.S)


def strip_data(page, data):
    if data:
        if page.count(data) != 1:
            raise ValueError("Saved page no longer contains the original data")
        page = page.replace(data, "", 1)
    return page.replace('<meta charset="utf-8" data-myrmia-encoding>\n', "", 1)


def shell(page):
    return _BLOCK.sub("", page, count=1)


def link(html, modules, data=""):
    """Insert dependencies as classic scripts before page code, never execute them in Python."""
    if not html.strip():
        raise ValueError("No page to link")
    if not modules and not data:
        return html
    # Keep the encoding declaration within the first 1024 bytes even for large inputs.
    marker = re.match(
        r"""\s*(?:<!doctype\s+html[^>]*>\s*)?(?:<html\b(?:[^>"']|"[^"]*"|'[^']*')*>\s*)?(?:<head\b(?:[^>"']|"[^"]*"|'[^']*')*>\s*)?""",
        html,
        re.I,
    )
    block = "<script data-myrmia-functions>\n" + "\n".join(modules) + "\n</script>\n"
    charset = '<meta charset="utf-8" data-myrmia-encoding>\n'
    return html[: marker.end()] + charset + data + (block if modules else "") + html[marker.end() :]


class _Scripts(HTMLParser):
    """Limit the integration lint to scripts and inline event handlers."""

    def __init__(self, source):
        super().__init__()
        self.fragments = []
        self.script = False
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.script = tag == "script" and dict(attrs).get("type", "") in (
            "",
            "module",
            "text/javascript",
            "application/javascript",
        )
        self.fragments.extend(v for k, v in attrs if k.startswith("on") and v)

    def handle_data(self, data):
        if self.script:
            self.fragments.append(data)

    def handle_endtag(self, tag):
        if tag == "script":
            self.script = False


def integration_errors(source, plan):
    """Catch common missed interfaces. A reference alone cannot prove execution."""
    page = "\n".join(_Scripts(shell(source)).fragments)
    errors = []
    for item in plan.get("functions", []):
        name = item["signature"].split("(")[0].strip()
        token = re.escape(name) + r"(?![\w$])"
        if re.search(r"\b(?:function|var|let|const)\s+" + token, page):
            errors.append(f"Remove the duplicate definition of {name}. Use the supplied global.")
        elif not re.search(r"(?<![\w$.])(?:(?:window|globalThis)\.)?" + token, page):
            errors.append(
                f"The provided {name} function is unused. Call it directly for its assigned operation and use the returned value."
            )
    return errors
