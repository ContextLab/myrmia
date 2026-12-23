"""Experimental preflight for generated assignments to text-only children."""

import re

from . import allocation, child_role, delivery_choice, project, resources

VERSION = 0


def intake(options, project, input_paths):
    if (
        VERSION == 1
        and options.get("queue_only")
        and options.get("sole_model")
        and options.get("format") == "auto"
        and options.get("plan")
        and project is None
        and not input_paths
        and not any(
            options.get(key)
            for key in ("files", "page_data", "allow_cloud", "confirm_delivery", "check", "router")
        )
    ):
        return {"child_assignment": 1}
    return {}


# Do not use a guessed basename for authorization. Start from the entire
# filename in an affirmative existence check, then require the same spelling
# as the object of a save instruction. This deliberately misses paraphrases.
_PROOF = re.compile(
    r"""(?i)^(?:the )?(?:file )?[`'"]?([\w./-]+(?: [\w./-]+){0,8}?)[`'"]? (?:must )?exists?(?=$|[.,;:]| and )"""
)
_ACTION = re.compile(
    r"(?i)^(?:(?:please )?save |(?:draft|write|prepare|compose) .+?\b(?:and|then) save )"
)
_INDIRECT = re.compile(
    r"(?i)\b(?:or|no|not|in[- ]memory|never|without|avoid|if|unless|until|parent|owner|example|explain|saying|whether|"
    r"describe|instructions?|quote|quoted|should|could|may|would|how|don['’]t)\b|[?]"
)


def conflict(part):
    goal, check = part["goal"], part["check"]
    proof = _PROOF.match(check)
    action = _ACTION.match(goal)
    if (
        not proof
        or not action
        or _INDIRECT.search(goal)
        or _INDIRECT.search(check)
        or re.search(r"""(?<!\w)['‘’"“”`]""", goal[: action.end()])
    ):
        return None
    path = proof[1]
    if not path.lower().endswith(delivery_choice.EXTENSIONS):
        return None
    # There must be one text-file reference in each field. TOKEN may match
    # only the final word of a path with spaces, so also check both full spans.
    for text in (goal, check):
        tokens = list(delivery_choice.TOKEN.finditer(text))
        if len(tokens) != 1 or not text[: tokens[0].end()].endswith(path):
            return None
    token = delivery_choice.TOKEN.search(goal)
    start = token.end() - len(path)
    if start < action.end():
        return None
    prefix = goal[action.end() : start]
    if not re.fullmatch(
        r"(?i)(?:(?:(?:it|this|that|(?:a|an|the) (?:short )?"
        r"(?:file|note|notice|text|report|draft|result|output|summary)) )?"
        r"""(?:to|as|in|into) )?[`'"]?""",
        prefix,
    ):
        return None
    return path


def contribution(path):
    return dict(
        goal=(
            f"Return only the text for {path} to the parent. Follow the original brief for "
            "this item, including consent and evidence requirements. The parent handles delivery."
        ),
        check=(
            f"Check the proposed text for {path} against the original brief for this item. "
            "Require its facts, constraints and format. Reject invented actions. "
            "Judge the content alone. Final delivery is the parent's responsibility."
        ),
    )


def validate_scope(part, target, names):
    # Preserve the board's checks on the original proposal. Only replace
    # the delivery duty when no other output or prerequisite was requested.
    goal, check = part["goal"], part["check"]
    allocation.check_group_fields(names, goal, check)
    project.child_selection([], None, part)
    kind, _, name, required = allocation.outputs(goal, [], check=check)
    if (
        kind == "binary"
        or any(resources.page_request(s) for s in (goal, check))
        or required
        and (required != ["named file"] or name != target)
    ):
        raise ValueError("Original proposal exceeds a single text contribution.")


def prepare(session, worker, draft, *, qualified):
    """Return the proposed parts and whether the original hints remain eligible."""
    parts = draft["subtasks"]
    if (
        not parts
        or session.request["options"].get("child_assignment") != 1
        or session.files
        or not child_role.eligible(worker)
    ):
        return parts, True
    matches = {i: p for i, part in enumerate(parts, 1) if (p := conflict(part))}
    if not matches:
        return parts, True
    names = allocation.targets(session)
    paths = list(matches.values())
    detail = dict(
        version=1,
        conflicts=[dict(part=k, path=v) for k, v in matches.items()],
        reason="A text-only child cannot save a file and verify its existence.",
    )
    if not qualified or not names or not set(paths) <= set(names):
        session.event("child_preflight", **detail, action="stop")
        raise ValueError(
            "Unmet requirement: the proposed text workers cannot save files. "
            "The requested delivery paths are unresolved. No file was delivered."
        )
    if (
        len(names) == len(parts) == len(matches) > 1
        and set(paths) == set(names)
        and all(re.fullmatch(r"[\w-]+(?:/[\w-]+)*\.\w+", p) for p in paths)
        and all(delivery_choice.literal(session.request["goal"], p, []) for p in paths)
    ):
        try:
            for part, path in zip(parts, paths):
                validate_scope(part, path, names)
        except ValueError as exc:
            detail["scope_error"] = str(exc)
        else:
            converted = [contribution(path) for path in paths]
            session.event("child_preflight", **detail, action="propose_content", proposed=converted)
            return converted, False
    session.event("child_preflight", **detail, action="discard_split")
    return [], False
