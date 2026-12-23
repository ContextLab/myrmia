"""Opt-in study of the final instruction for one named text reply."""

VERSION = 0
HANDOFF = 2
# Preserve the original UTF-8 budgets. A smaller prompt can keep an extra page
# in a tight window and thereby leave substantially less room for the answer.
FINISH = (
    "\nCheck evidence, preserve conditions and give supported alternatives. "
    "Need a decision? Ask first. If authorized, finish with ONLY the file text. "
    "No write tools needed. Never mix text and commands."
)
CORRECTION = (
    "If ready and authorized, reply with file text alone. Myrmia stages it. "
    "No write tools needed. Ask first if a decision is needed."
)


def apply(session, req, role, root, position):
    """Move only our generated instruction, after evidence packing in both forms."""
    from . import decisions

    if session.request["options"].get("writer_version") != HANDOFF or role["kind"] != "solve":
        return
    reason = decisions.writer_fallback(session, role, req, root, channel_only=True)
    if not reason and not position:
        reason = "context"
    if not reason and not req.prompt.startswith(
        decisions.HINT + "# Goal\n" + session.request["goal"] + "\n"
    ):
        reason = "framing"
    if not reason:
        start, old = position
        prompts = [req.prompt]
        if "compact_prompt" in req.meta:
            prompts.append(req.meta["compact_prompt"])
        if len(old.encode()) != len(FINISH.encode()) or not all(
            text.startswith(old, start) for text in prompts
        ):
            reason = "framing"
        else:
            moved = [p[:start] + p[start + len(old) :] + FINISH for p in prompts]
            req.prompt = moved[0]
            if len(moved) == 2:
                req.meta["compact_prompt"] = moved[1]
            req.meta["writer_handoff"] = True
    session.event(
        "writer_handoff",
        role=role,
        version=HANDOFF,
        fallback=reason,
        offset=None if reason else position[0],
    )
