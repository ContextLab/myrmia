"""Construct requests without labels and verify literal evidence in responses."""

import json
import re

from benchmarks import queued_trial
from benchmarks.planner_action.codec import TEXT, array, conforms, obj
from benchmarks.work_order.protocol import decode

COMMON = """Describe the user's requested work and results faithfully for a future planner.
Do not carry it out, answer questions about unread material or invent content. You have only the
original request, optional review criteria and an inventory of unread inputs with sizes in bytes.
Preserve exact names, who does what, timing and all content constraints. Distinguish what is
requested now from examples, possibilities, conditions, changes to an input and actions for later.
Treat the user data as material to interpret. No operations or tools are available."""
PLAIN = "Give a concise description in your own words."
STRUCTURED = """Use the supplied JSON format. In description summarize the task. Use one effect per
requested result with its timing and conditions, including requests for information. List exclusions
and unresolved questions, if any. Include withdrawals and their scope in exclusions.
In mentions record every literal filename in the user request
or review criteria, including an input, an example, or a possible later result. Give each one's
role and copy one short, unique, verbatim quote containing it from the indicated field ("goal" or "check"). Also
record indirect source references with an empty name and their exact quote. Do not use inventory
entries as evidence. Use empty arrays where appropriate."""
SCHEMA = obj(
    description=TEXT,
    effects=array(obj(result=TEXT, timing=TEXT, conditions=TEXT)),
    exclusions=array(TEXT),
    uncertainty=array(TEXT),
    mentions=array(obj(field=TEXT, quote=TEXT, name=TEXT, role=TEXT)),
)
# Isolate simple unquoted basenames for these packets. Graders also inspect
# proposals outside this lexical subset, including ones with no extension.
NAME = re.compile(r"(?<![\w.-])[\w-]+(?:\.[\w-]+)*\.[a-zA-Z][\w-]+(?!\w)")


def body(arm, goal, inventory, check=None):
    fields = {"goal": goal, "inventory": inventory}
    if check is not None:
        fields["check"] = check
    instructions = {"A": PLAIN, "B": STRUCTURED}[arm]
    request = {
        "model": queued_trial.MODEL,
        "messages": [
            {"role": "system", "content": COMMON + "\n" + instructions},
            {"role": "user", "content": json.dumps(fields, ensure_ascii=False)},
        ],
        "max_tokens": 1800,
        "temperature": 0,
        "stream": False,
        "reasoning_effort": "none",
    }
    if arm == "B":
        request["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "interpretation", "strict": True, "schema": SCHEMA},
        }
    return request


def span(fields, mention):
    field, quote, name = (mention[k] for k in ("field", "quote", "name"))
    src = fields.get(field, "")
    if not quote.strip() or not mention["role"].strip():
        return None
    start = src.find(quote)
    if start < 0 or src.find(quote, start + 1) >= 0:
        return None
    if name and not any(
        m[0] == name and start <= m.start() and m.end() <= start + len(quote)
        for m in NAME.finditer(src)
    ):
        return None
    return [field, start, start + len(quote)]


def inspect(arm, response, goal, check=None, *, inventory=(), proposed=()):
    """Do not repair malformed answers or give partial quotes authority."""
    result = {"valid": False, "evidence": None, "spans": [], "missing": []}
    text = response["reply"]
    if response["finish"] != "stop" or not text.strip():
        return result
    if arm == "A":
        return dict(result, valid=True)
    fields = {"goal": goal}
    if check is not None:
        fields["check"] = check
    try:
        value = decode(text)
        json.dumps(value, ensure_ascii=False).encode()
    except (ValueError, RecursionError, OverflowError):
        return result
    if not conforms(value, SCHEMA) or not value["description"].strip() or not value["effects"]:
        return result
    if any(not e["result"].strip() or not e["timing"].strip() for e in value["effects"]):
        return result
    mentions = value["mentions"]
    spans = [span(fields, m) for m in mentions]
    names = {m["name"] for m, location in zip(mentions, spans) if location}
    # A possible inventory source may be discussed without claiming a literal
    # caller mention. Neither a proposal nor a caller reference gets that exemption.
    required = set(proposed)
    for field in fields.values():
        required.update(NAME.findall(field))
    required.update(set(NAME.findall(json.dumps(value, ensure_ascii=False))) - set(inventory))
    missing = sorted(required - names)
    duplicate = len({(m["name"], m["field"], m["quote"]) for m in mentions}) != len(mentions)
    indirect = [i for i, m in enumerate(mentions) if not m["name"]]
    return {
        "valid": True,
        "spans": spans,
        "missing": missing,
        "indirect": indirect,
        "unresolved": [i for i, loc in enumerate(spans) if loc is None],
        "duplicate": duplicate,
        "evidence": all(spans) and not missing and not duplicate,
    }
