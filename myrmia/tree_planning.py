"""Opt-in limit on optional document planning. Execution retains the whole balance."""

import re
from urllib.parse import urlsplit

from . import resources


# A direction to use the supplied records is ordinary evidence work. Protect
# explicit process requirements in either the request or its acceptance test.
_WORKFLOW = re.compile(
    r"(?i)\b(?:plan(?:s|ning|ner)?|decompos\w*|sub[- ]?tasks?|delegat\w*|parallel|"
    r"independent(?:ly)?|agents?|workers?|models?|nodes?|tools?|reviewers?|"
    r"browser|browse|web|internet|online|research|external|outside sources?|"
    r"scratch[- ]?pads?|workflows?|python|scripts?|terminal|shell|api|"
    r"search|look up|https?|www|split|divid(?:e|ing)|break (?:up|down)|"
    r"sub[- ]?agents?|specialists?|experts?|assistants?|teammates?|collaborat\w*|"
    r"separately|before answering|orchestrat\w*|assign (?:this|each|the)|"
    r"calculator|sql|sqlite\w*|excel|pandas|interpreter|commands?|plugins?|connectors?|"
    r"read[-_ ]file|\w+_\w+\b(?!\.\w)|invoke|execute|run (?:a |the )?(?:program|code)|"
    r"gpt\w*|chatgpt|gemini|claude|llama\w*|qwen\w*|ollama|copilot)\b"
)


def configure(session, worker, *, planning, text, routed, discovery):
    """Return whether to skip the draft. Never change the required call floor."""
    options = session.request["options"]
    remaining = None if session.limit is None else session.limit - session.used
    pair = resources.minimum()
    windows = session.events("window")
    preview = session.events("preview")
    floor = session.minimum
    if not planning:
        reason = "planning already bypassed"
    elif not text or routed or options.get("has_project") or options.get("accounting") or discovery:
        reason = "unsupported workflow"
    elif (
        worker["kind"] != "openai"
        or worker["provider"]
        or worker["est_cost_per_call"] != 0
        or urlsplit(resources.endpoint(worker)).hostname not in ("localhost", "127.0.0.1", "::1")
        or session.store.service_slots != 1
    ):
        reason = "requires one local unpriced service"
    elif not (
        preview
        and preview[-1]["data"]["estimate"]["merges"]
        and session.document_roles
        and all(f["text"] for f in session.files)
        and windows
        and "fallback" not in windows[-1]["data"]["source"]
    ):
        reason = "requires a measured document tree"
    elif any(_WORKFLOW.search(s) for s in (session.request["goal"], options.get("check") or "")):
        reason = "explicit workflow"
    elif session.deadline is None or remaining is None or remaining < floor + pair:
        reason = "requires finite limits and two optional calls"
    else:
        reason = "leave room for repair and review"
        session.planning_margin = pair
    active = bool(session.planning_margin)
    cap = remaining - floor - pair if active else None
    session.event(
        "tree_planning",
        active=active,
        reason=reason,
        remaining=remaining,
        mandatory=floor,
        margin=session.planning_margin,
        draft_limit=cap,
    )
    return cap == 0


def check_split(session, estimate, discovery):
    """Decline only optional proposals whose extra work would consume the margin."""
    if session.planning_margin and (
        session.limit - session.used < estimate["minimum"] + discovery + session.planning_margin
    ):
        raise ValueError("Optional split would spend the document repair and review margin")


def handoff(session, rid):
    """The final tree may differ from the preview if the serving window changed."""
    available = session.store.available_calls(session.store.get_run(rid))
    required = session.store.unfunded_calls(rid)
    session.event(
        "tree_handoff",
        planning_calls=session.used,
        remaining=available,
        required=required,
        spare=available - required,
        shortfall=max(0, required + session.planning_margin - available),
    )
