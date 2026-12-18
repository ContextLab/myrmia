"""Plain-text explanations drawn from verified, persisted computations."""

from .task_graph import _json, require


def explain_query(graph):
    answer = graph.verified_result()
    start, mode, binder, unit, domain, scores = answer.plan.contract
    lines = []
    if graph._edition:
        lines.append(b"".join(graph.stream(next(graph.sources()))).decode())
    lines.append(
        f"Starting from {_json(domain or (start,))}, compute {mode} over {binder} ({unit})."
    )
    for number, step in enumerate(answer.steps, 1):
        op, args, _ = answer.plan.rules[step.rule]
        if op == "edge":
            scope, relation = args
            text = f"Follow {_json(relation)} from {_json(step.subject)} in scope {_json(scope)}."
            places = [f"source {i + 1}, row {j + 1}" for i, j in step.evidence]
            text += " Matched " + ", ".join(places) + "." if places else " No matching rows."
        else:
            parents = ", ".join(str(k + 1) for k in step.parents)
            operation = {
                "via": "Follow each intermediate in order",
                "filter": f"Keep only {_json(args)}",
                "both": "Keep shared endpoints",
                "union": "Combine both lists",
            }[op]
            text = f"{operation} using steps {parents}."
        lines.append(f"{number}. {text} Result {_json(step.values)}.")
    if scores:
        lines.append(f"The supplied scores are {_json(scores)}.")
    roots = ", ".join(str(i + 1) for i in answer.roots)
    lines.append(f"Applying {mode} to steps {roots} gives {_json(answer.answer)}.")
    return "\n".join(lines)


def verify_decision(graph, result):
    """Reconstruct each cited chain and compare the final decision independently."""
    from .task_decision import _QUESTION, _TEST, _ACCEPTS, _NEXT, _ENTRY

    parts = [b"".join(graph.stream(ref)).decode() for ref in result.evidence]
    query = next(m for p in parts if (m := _QUESTION.fullmatch(p)))
    scope, mode = query[1], query[2]
    details = []
    tests = {}
    alternatives = {}
    classes = set()
    for n, text in enumerate(parts, 1):
        first, *rows = text.splitlines()
        if text.startswith("Class register."):
            labels = sorted({entry[3] for entry in _ENTRY.finditer(text) if entry[1] == scope})
            classes.update(labels)
            details.append(f"Edition {scope} lists {', '.join(labels) or 'no class'} (source {n}).")
            continue
        test = _TEST.fullmatch(first)
        label = test or _ACCEPTS.fullmatch(first)
        if not label:
            continue
        # Evaluate the original rows directly, independent of emitted path jobs.
        edges = {}
        for line, row in enumerate(rows, 2):
            edge = _NEXT.fullmatch(row)
            edges[edge[1]] = (line, edge[2])
        value = label[2]
        path = []
        while value in edges:
            require(len(path) < len(edges), "Unresolved cycle")
            line, value = edges[value]
            path.append(line)
        (tests if test else alternatives)[label[1]] = value
        verb = " " if test else " accepts "
        lines = ", ".join(map(str, path))
        details.append(f"{label[1]}{verb}{value} (source {n}, lines {lines}).")

    failed = tuple(sorted(name for name, v in tests.items() if v != "passed"))
    passed = not failed if mode == "All" else len(failed) < len(tests)
    options = tuple(sorted(name for name, v in alternatives.items() if passed and v in classes))
    if len(classes) != 1:
        status = "missing" if not classes else "conflict"
        require(result.status == status and result.eligible is None and result.destinations == ())
        verdict = f"Eligibility is undetermined. Classification for edition {scope} is unresolved ({status})."
    else:
        status = "authorized" if options else "no match" if passed else "failed"
        require(
            result.status == status
            and result.destinations == options
            and result.eligible is bool(options)
            and result.failed == (() if passed else failed),
            "Decision disagrees with sources",
        )
        verdict = (
            "Eligible for " + ", ".join(options) + "."
            if options
            else "Ineligible. No destination accepts the class."
            if passed
            else "Ineligible. Required tests failed."
        )
    return "\n".join([query[0], verdict, *details])
