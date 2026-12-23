"""The prompt interface uses the same persisted, reviewed tasks as the board."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from collections.abc import Mapping
from os import PathLike

from . import (
    allocation,
    child_assignment,
    communication,
    diagnostics,
    destination,
    delivery_choice,
    delivery_scope,
    project as sources,
    resources,
    route_agreement,
    board,
    openjev,
    planning,
    tree_planning,
    webplan,
    submission,
)
from .api import Client, Job, LM_STUDIO, OLLAMA
from .documents import DocumentOptions
from .routing import Router


SPLIT_INSTRUCTIONS = (
    "Child notes may share sources. Check repeated claims. Honor the user's requested format."
)
PAGE_INSTRUCTIONS = (
    "Treat the original request as the creative brief. Implement one polished, "
    "responsive HTML page with inline CSS and JavaScript, no external resources. "
    "Integrate the behavior and visual design handoffs when supplied. Resolve "
    "conflicts in favor of the brief. Use a distinctive visual hierarchy and "
    "visible feedback. Preserve requested names, controls and identifiers. "
    "Check initial state and transitions against the worked examples."
)


class PromptError(RuntimeError):
    """A prompt stopped without an accepted answer. Reopen run_id with Client.run."""

    def __init__(self, run):
        self.run_id = run.id
        self.status = run.status
        state = run.snapshot()
        reason = state["run"]["error"]
        if not reason:
            reason = next(
                (
                    e["detail"]["evidence"]
                    for e in reversed(run.events())
                    if e["type"] == "test_requested"
                ),
                "No accepted output",
            )
        self.category, self.task_id, self.hint = diagnostics.explain(reason, state["tasks"])
        if run._client._store.has_submission(run.id):
            for event in submission.load(run._client._store, run.id).events("discarded_plan"):
                if "TimeoutError" in event["data"].get("reason", ""):
                    reason = f"{reason} (earlier planning request timed out)"
                    break
        super().__init__(f"{self.run_id} ({self.status}) — {reason}")


def local_default(client):
    """Use an enabled local model, then probe loopback servers without installing anything."""
    rows = client.workers()
    local = [w for w in rows if w["enabled"] and board.local_worker(w)]
    if local:
        return min(local, key=lambda w: (w["tier"], w["name"], w["id"]))["id"]
    for endpoint in (LM_STUDIO, OLLAMA):
        try:
            from .admission import bounded

            session = submission.current.get()
            remaining = session.remaining() if session else None
            available = bounded(
                lambda endpoint=endpoint: client.discover(endpoint=endpoint),
                min(10, remaining or 10),
            )
        except (OSError, KeyError, TypeError, ValueError):
            continue
        for model in available:
            if not any(
                w["model"] == model and (not w["enabled"] or w["endpoint"] == endpoint)
                for w in rows
            ):
                return client.add_worker(model, endpoint=endpoint)
    raise ValueError("Start a local chat model in LM Studio or Ollama, or select a worker.")


def web_parts(prompt):
    """Give the implementer two independently checked, concrete handoffs."""
    return [
        dict(
            goal=f"{role}\n\nOriginal creative brief:\n{prompt}\n\n"
            "Return only your handoff to the developer, up to 300 words. "
            "Honor the brief's exact names, selectors and constraints. Do not build the page.",
            check=criterion,
        )
        for role, criterion in [
            (
                "Specify the behavior. Supply concise pseudocode for the core operation, "
                "including initial state, updates and rendering. Trace a normal interaction "
                "and a boundary case with concrete expected results. Include recovery or "
                "undo semantics and export integrity where requested.",
                "Review the handoff on paper. Independently work through its examples. "
                "Check that the transitions and expected results agree with the brief, "
                "including the boundary case. Flag any contradictions.",
            ),
            (
                "Design the interface. Give a distinctive visual concept grounded in the "
                "brief, a layout at desktop and 360px, and reusable CSS declarations for "
                "type, colors, spacing and the main visual. Specify how controls communicate "
                "state, focus and feedback while remaining readable and easy to touch.",
                "Review the proposed design only. Check how its visual hierarchy, concrete "
                "CSS and control placement serve this particular brief, including narrow "
                "screens and legible state changes. Reject generic design advice.",
            ),
        ]
    ]


def complete(client, prompt, *, project=None, input_paths=(), **options):
    if options.get("paragraph_labels") is False:
        options.pop("paragraph_labels")
    if options.get("confirm_delivery") is False:
        options.pop("confirm_delivery")
    if options.get("project_tokenizer") is None:
        options.pop("project_tokenizer", None)
    guide = (
        sources.GUIDE_VERSION == 1
        and project is not None
        and options.get("project_tokenizer") == "llama.cpp"
        and options.get("sole_model")
        and options.get("format") == "auto"
        and options.get("documents") == DocumentOptions(context=4096)
        and options.get("plan")
        and not input_paths
        and not any(
            options.get(k)
            for k in (
                "router",
                "queue_only",
                "check",
                "shared_pool",
                "files",
                "allow_cloud",
                "page_data",
                "preserve_recheck",
                "protect_tree_recheck",
            )
        )
    )
    with submission.intake(
        client._store,
        "ask",
        prompt,
        **{k: v for k, v in options.items() if k not in ("files", "router", "page_data")},
        **({"communication_version": communication.VERSION} if options.get("shared_pool") else {}),
        **({"project_guide": 1} if guide else {}),
        **child_assignment.intake(options, project, input_paths),
        **route_agreement.intake(options, project, input_paths),
        has_project=project is not None,
        **board._context({}, options.get("documents")),
    ) as session:
        if input_paths:
            options["files"] = session.cli_files(input_paths)
        # Preserve the bounded originals even if the requested route or
        # execution limits are rejected before a Run can be created.
        files = options.get("files")
        if files is not None:
            if not isinstance(files, Mapping) or any(
                not isinstance(v, str) for pair in files.items() for v in pair
            ):
                raise TypeError("Files must map names to text")
            options["files"] = files = dict(files)
        board._capture(
            session, {}, [dict(name=k, content=v) for k, v in (files or {}).items()], project
        )
        if "confirm_delivery" not in options:
            return _complete(client, prompt, session=session, project=project, **options)
        pending = delivery_choice.ask(client, session, options, prompt)
    raise pending


def _complete(
    client,
    prompt,
    *,
    session,
    project,
    sole_model=False,
    worker,
    files,
    check,
    format,
    max_calls,
    deadline,
    allow_cloud,
    documents,
    plan,
    router=None,
    page_data=None,
    queue_only=False,
    preserve_recheck=False,
    protect_tree_recheck=False,
    paragraph_labels=False,
    shared_pool=False,
    project_tokenizer=None,
):
    if type(paragraph_labels) is not bool:
        raise ValueError("Use a boolean paragraph_labels setting")
    if type(shared_pool) is not bool:
        raise ValueError("Use a boolean shared_pool setting")
    if type(protect_tree_recheck) is not bool:
        raise ValueError("Use a boolean protect_tree_recheck setting")
    if type(preserve_recheck) is not bool:
        raise ValueError("Use a boolean preserve_recheck setting")
    encoded = None
    if page_data is not None and project is None and not files:
        encoded = webplan.encode_data(page_data)
        session.capture([("page-data.json", encoded)], page_data=True)
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 16000:
        raise ValueError("Enter a prompt of 1 to 16,000 characters")
    if format not in ("auto", "text", "html") or type(plan) is not bool:
        raise ValueError("Use auto, text or html and a boolean plan")
    if max_calls is not None and (type(max_calls) is not int or max_calls < 2):
        raise ValueError("Allow at least two calls for a reviewed answer")
    if check is not None and (not isinstance(check, str) or not check.strip()):
        raise ValueError("Specify nonempty review criteria")
    confirmed = session.request["options"].get("confirm_delivery")
    destinations = allocation.targets(session)
    write = allocation.grouped(destinations)
    if write and (not queue_only or format != "auto"):
        raise ValueError(
            "Unmet requirement: multiple or nested output files require automatic queued delivery."
        )
    held = delivery_scope.held(session)
    page = (
        not held
        and not confirmed
        and not write
        and (
            format == "html"
            or (
                format == "auto"
                and (
                    resources.page_request(prompt)
                    or resources.page_request(check or "")
                    or resources.html_output(
                        allocation.outputs(prompt, session.files, check=check)[2]
                    )
                )
            )
        )
    )
    if page_data is not None and (not page or files):
        raise ValueError("Use page_data with an HTML prompt and no document inputs")
    name = "index.html" if page else "response.txt"
    if project is not None and (page or files):
        raise ValueError("Use a project directory alone for a text answer")
    if project_tokenizer is not None and (
        project_tokenizer != "llama.cpp"
        or project is None
        or not sole_model
        or router is not None
        or allow_cloud
        or (documents and documents.evidence_fraction is not None)
    ):
        raise ValueError(
            "Project token counting requires a local sole_model project without paged reading"
        )
    if sole_model and (worker is None or router is not None):
        raise ValueError("Select one explicit worker without a router for sole_model")
    if confirmed:
        session.remaining()
    else:
        session.limits(*board.limits(dict(max_calls=max_calls, deadline=deadline)))
    named = bool(
        queue_only and destinations and not page and format == "auto" and (not write or not files)
    )
    if named and files:
        # A router can itself start work. Validate the user's order first.
        [target] = destinations
        request = session.events("requested_files")[-1]["data"]
        if (
            request["outputs"] != ["named file"]
            or request["edit_targets"]
            or request["in_place"]
            or not destination.attachment_order(prompt, check, target, files)
        ):
            raise ValueError(
                f"Unmet requirement: recognized {target!r}, but could not confirm a request "
                "for one new text file from attachments now. Use a direct order such as "
                "'Write result.txt with the answer from notes.txt.'"
            )
        name = board.output_name({"goal": prompt, "check": check or prompt}, session.files)
        if name != target:
            raise ValueError("Unmet requirement: the requested output name changed.")
    decision = None
    if router is not None:
        if worker is not None or not isinstance(router, Router):
            raise ValueError("Use a router or a fixed worker, never both")
        # Routing is a caller-provided callback. It may itself submit a job.
        session.event(
            "external_router", accounting="caller-managed callback, outside measured model policy"
        )
        decision = router.decide(prompt)
        session.remaining()
        worker = decision.route.worker
        plan = plan and decision.route.plan
    job = Job(
        prompt,
        worker if worker is not None else "",
        check or prompt,
        files={} if files is None else files,
        title=prompt.strip().splitlines()[0][:80],
        max_calls=max_calls,
        deadline=deadline,
        allow_cloud=allow_cloud,
        documents=DocumentOptions() if documents is None else documents,
    )
    body = job._body()
    if page:
        name = board.output_name(dict(body, mode="page"), session.files)
        # The page instructions consume context and can turn a short
        # attachment into a hierarchy of document reads.
        body["instructions"] = PAGE_INSTRUCTIONS
    if worker is None:
        from dataclasses import replace

        job = replace(job, worker=local_default(client))
        body["worker"] = job.worker
    selected = board.selected_worker(client._controller, body)
    if confirmed:
        delivery_choice.check_worker(session, selected)
    else:
        session.select(selected, allow_cloud, sole_model)
    if write:
        allocation.select_group(session, selected, documents=bool(job.files))
        session.event("write_required", reason="grouped file delivery requires a continuation")
        name = None
    elif named and not job.files:
        name = board.output_name(body, session.files)
        if not name or name.lower().endswith((".patch", ".diff")):
            raise ValueError("Unmet requirement: use a reviewed text file.")
    if project_tokenizer:
        from . import project_tokens

        project_tokens.check_worker(selected)
    if any(
        f["name"].casefold() == (name or "").casefold() or f["name"].casefold().startswith("child-")
        for f in body["files"]
    ):
        raise ValueError(f"Rename inputs named {name} or beginning with child-")
    # Reuse attachment validation and the document scheduler's estimate before any inference.
    kind = allocation.contract(session, text_only=not (page or named), check=check)
    minimum = resources.minimum(write=write)
    readers = 0
    if job.files:
        estimate = board.submit(
            client._controller, body, True, options=job.documents, reply_name=name
        )
        session.event("preview", estimate=estimate)
        minimum = estimate["minimum"]
        readers = estimate["sections"] + estimate["merges"]
    if page:
        minimum = resources.minimum(readers=readers, browser=True)
    if max_calls is not None and max_calls < minimum:
        raise ValueError(f"Allow at least {minimum} calls for generation and review")
    need_read = allocation.discovery(session)
    readers += need_read
    if need_read:
        minimum += need_read
        session.event(
            "discovery", minimum=minimum, reason="source ranges absent from initial handoff"
        )
        if max_calls is not None and max_calls < minimum:
            raise ValueError("Insufficient calls to inspect remaining project ranges before review")
    allocation.protect_plan(session, readers=readers, browser=page, write=write)
    # A fully supplied short question can use the reviewed answer path directly.
    # Skip discretionary planning in a cold serial queue, preserving explicit work.
    if (
        plan
        and not page
        and kind == "text"
        and session.limit is not None
        and session.files
        and len(prompt.split()) > 1
        and prompt.count("?") == 1
        and prompt.strip().endswith("?")
        and all(f["text"] for f in session.files)
        and allocation.supplied(session)
        and not readers
        and session.store.service_slots == 1
        and len(prompt.encode()) <= 1200
    ):
        session.event(
            "direct", reason="short question and complete text fit one reviewed assignment"
        )
        plan = False
    if (
        plan
        and not page
        and job.files
        and readers > 1
        and session.limit is not None
        and session.limit - session.used <= session.minimum + 1
        and session.store.service_slots == 1
        and session.deadline is not None
    ):
        # The document hierarchy already defines the required split. A single
        # spare turn cannot support both inspection and a planning response.
        session.event(
            "direct",
            reason="protect mandatory document tree and review",
            readers=readers,
            minimum=session.minimum,
            available=session.limit - session.used,
        )
        plan = False
    if plan and allocation.protect_execution(
        session,
        selected,
        readers,
        page,
        write=write,
        adaptive=page
        and not job.files
        and (max_calls is None or max_calls >= resources.planned_page()),
    ):
        plan = False
    assessment = None
    if (
        plan
        and not page
        and not session.files
        and not sole_model
        and router is None
        and not allocation.samples(
            session.store, allocation.identity(selected, session.store.service_slots, session)
        )
        and not selected["provider"]
        and selected["endpoint"] in {OLLAMA, LM_STUDIO}
        and (max_calls is None or max_calls >= minimum + 2)
    ):
        label, score, attempted = openjev.assess(prompt)
        if attempted:
            if not session.used:
                session.charge()
            if max_calls is not None:
                body["max_calls"] -= 1
                max_calls -= 1
            plan = not openjev.direct(label, score)
            assessment = dict(label=label, score=score, planning_allowed=plan)
    if plan and not page and (max_calls is None or max_calls >= minimum + 1):
        if allocation.draft_choice(
            session,
            selected,
            enabled=preserve_recheck,
            direct=kind == "text"
            and not readers
            and router is None
            and allocation.supplied(session),
            readers=readers,
        ):
            plan = False
    if (shared_pool or protect_tree_recheck) and tree_planning.configure(
        session,
        selected,
        planning=plan,
        text=(kind == "text" or (named and bool(job.files))) and not page,
        routed=router is not None,
        discovery=need_read,
    ):
        plan = False
    agreement = None
    automatic_parts = False
    adaptive = bool(
        page
        and plan
        and not job.files
        and (max_calls is None or max_calls >= resources.planned_page())
    )
    if page:
        body.update(
            subtasks=web_parts(prompt)
            if plan and not adaptive and (max_calls is None or max_calls >= minimum + 4)
            else [],
            instructions="" if adaptive else PAGE_INSTRUCTIONS,
        )
    elif plan and (max_calls is None or max_calls >= minimum + 1):
        qualified = (
            named or kind == "text" and (bool(readers - need_read) or allocation.supplied(session))
        )
        try:
            draft = planning.draft(
                selected,
                prompt,
                text_only=not write,
                independent=not write and readers == need_read and selected["kind"] == "openai",
            )
        except ValueError as exc:
            session.remaining()
            recoverable = str(exc) == diagnostics.PROJECT_STOP or any(
                reason in str(exc)
                for reason in (
                    "Project context cannot fit with reply reserve",
                    "TimeoutError:",
                    "token limit",
                    "No planning calls left",
                    "Tool loop stopped",
                    "page limit",
                    "Mandatory work cannot fit",
                    "Remaining worker window: forecast_miss",
                )
            )
            if named and str(exc).startswith(("Unusable ", "Expected a plan", "The planner")):
                recoverable = True
            if project_tokenizer or not qualified or session.identity_failure or not recoverable:
                raise
            session.event("discarded_plan", reason=str(exc))
            draft = None
        if max_calls is not None:
            body["max_calls"] = session.limit - session.used
        session.event("draft", fields=draft)
        draft = draft or {"title": job.title, "subtasks": []}
        body["title"] = draft["title"]
        parts, hints = child_assignment.prepare(session, selected, draft, qualified=qualified)
        if parts:
            proposed = dict(
                body,
                subtasks=parts,
                instructions=SPLIT_INSTRUCTIONS,
            )
            original_roles = session.document_roles, session.document_dependencies
            try:
                if named:
                    board.check_assignments(parts, session.files)
                revised = board.submit(
                    client._controller,
                    proposed,
                    True,
                    options=job.documents,
                    reply_name=name,
                    automatic_parts=True,
                )
                discovery = allocation.discovery(session, parts=parts)
                session.event(
                    "proposal_tree",
                    estimate=dict(revised, minimum=revised["minimum"] + discovery + int(write)),
                    planning_calls=session.used,
                    required_reads=discovery,
                    acknowledgement=int(write),
                )
                tree_planning.check_split(session, revised, discovery)
                selected_parts = allocation.decide(
                    session,
                    selected,
                    parts=len(parts),
                    readers=revised["sections"] + revised["merges"] + discovery,
                    eligible=qualified,
                    write=write,
                )
            except ValueError as exc:
                if not qualified:
                    raise
                selected_parts = 0
                session.event("discarded_plan", reason=str(exc))
            if selected_parts:
                body = proposed
                automatic_parts = True
            elif session.planning_margin:
                session.document_roles, session.document_dependencies = original_roles
        if not held:
            agreement = route_agreement.consider(session, selected, draft, readers)
        if agreement:
            destinations = agreement["filenames"]
            write = allocation.grouped(destinations)
            name = None if write else destinations[0]
            allocation.protect_plan(session, readers=readers, write=write)
            hints = False
        if hints and draft.get("instructions") and (not parts or body.get("subtasks")):
            # The text route cannot adopt a new artifact request from a planner.
            suggestions = dict(instructions=draft["instructions"], check=draft.get("check", ""))
            page_terms = r"(?i)\b(?:web\s*(?:page|site|app)|html|interactive app)\b"
            try:
                if write:
                    allocation.check_group_fields(destinations, *suggestions.values())
                selected_files = sources.selection(session)
                sources.child_selection(
                    session.files,
                    selected_files,
                    dict(goal=suggestions["instructions"], check=suggestions["check"]),
                )
                for suggestion in suggestions.values():
                    sources.read_targets(session.files, suggestion, selected_files)
                incompatible = any(
                    (
                        selected_files is not None
                        and not sources.named(session.files, text, text_only=False)
                        <= selected_files
                    )
                    or allocation.brief(text, session.files)[0] in {"artifact", "binary"}
                    or resources.page_request(text)
                    or (re.search(page_terms, text) and not re.search(page_terms, prompt))
                    for text in suggestions.values()
                )
            except ValueError:
                # Optional hints never add a prerequisite to an accepted job.
                incompatible = True
            if incompatible or held:
                session.event(
                    "discarded_suggestion", reason="incompatible with the requested text route"
                )
            else:
                session.event("owner_suggestion", **suggestions)
    if adaptive:
        session.event(
            "page_reservation", minimum=resources.planned_page(), available_calls=max_calls
        )
    elif not body.get("subtasks") or page:
        selected_parts = allocation.decide(
            session,
            selected,
            parts=len(body.get("subtasks", [])),
            readers=readers,
            browser=page,
            write=write,
        )
        if page and not selected_parts:
            body["subtasks"] = []
    resolution = None
    if (
        not confirmed
        and not held
        and plan
        and name == "response.txt"
        and not job.files
        and not body.get("subtasks")
    ):
        resolution = destination.review(session, selected)
    fields = {
        k: body.get(k)
        for k in ("title", "check", "instructions", "subtasks", "worker", "max_calls")
    }
    with client._store.atomic():
        current = submission.load(client._store, session.id)
        if not current or current.row["status"] != "received" or current.row["run_id"]:
            raise ValueError("The request is no longer awaiting assignment.")
        if confirmed:
            delivery_choice.check_worker(current, board.selected_worker(client._controller, body))
        if agreement:
            route_agreement.bind(
                current, agreement, board.selected_worker(client._controller, body)
            )
        if resolution:
            if "name" in resolution:
                name = destination.bind(current, resolution)
            else:
                session.event("destination_review", version=1, **resolution)
        from . import child_role, single_review

        session.event(
            "assignment",
            fields=fields,
            **single_review.assignment_policy(current, selected, fields),
            **child_role.assignment(selected, sole_model, fields.get("subtasks"), page),
        )
        if not queue_only and not client._serving:
            allocation.check_isolation(session, selected)
        body["deadline"] = session.remaining()
        rid = board.submit(
            client._controller,
            body,
            options=job.documents,
            reply_name=name,
            automatic_parts=automatic_parts,
        )["run_id"]
        if session.planning_margin:
            tree_planning.handoff(session, rid)
        session.finish("linked", rid)
        if assessment:
            client._store.log_event(
                rid, client._store.get_run(rid)["root_task_id"], "openjev", assessment
            )
        if decision is not None:
            client._store.log_event(
                rid,
                client._store.get_run(rid)["root_task_id"],
                "routing",
                dict(
                    label=decision.label,
                    score=decision.score,
                    reason=decision.reason,
                    worker=worker,
                    planning_allowed=plan,
                ),
            )
        if adaptive or encoded:
            tid = client._store.get_run(rid)["root_task_id"]
            settings = {"pending": adaptive}
            if encoded:
                path = Path(client._store.state_dir, "runs", rid, "inputs", tid, "page-data.json")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(encoded)
                settings["data"] = {
                    "names": list(page_data),
                    "sha256": hashlib.sha256(encoded).hexdigest(),
                }
                client._store.log_event(
                    rid, tid, "inputs", {"files": [f"inputs/{tid}/page-data.json"]}
                )
            client._store.set_page_plan(tid, settings)
    run = client.run(rid)
    if queue_only:
        return run
    run.wait(only=True)
    if run.status != "completed":
        raise PromptError(run)
    artifacts = run.artifacts()
    if session.request["options"].get("document_format"):
        from . import document_format, file_sets

        store = client._store
        task = store.get_task(store.get_run(rid)["root_task_id"])
        if document_format.applies(session, task):
            if len(artifacts) != 1:
                raise PromptError(run)
            relative = artifacts[0].relative_to(Path(store.state_dir, "runs", rid).resolve())
            checked = file_sets.require_publication(store, rid, relative.as_posix())
            return checked[document_format.NAME].decode()
    (result,) = artifacts
    return result.read_text(encoding="utf-8")


def ask(
    prompt: str,
    *,
    state_dir: str | PathLike | None = None,
    worker: str | None = None,
    files: Mapping[str, str] | None = None,
    project: str | PathLike | None = None,
    sole_model: bool = False,
    check: str | None = None,
    format: str = "auto",
    max_calls: int | None = 16,
    deadline: str | int | None = "10m",
    allow_cloud: bool = False,
    documents: DocumentOptions | None = None,
    plan: bool = True,
    preserve_recheck: bool = False,
    protect_tree_recheck: bool = False,
    paragraph_labels: bool = False,
    shared_pool: bool = False,
    project_tokenizer: str | None = None,
    router: Router | None = None,
    page_data: dict[str, object] | None = None,
) -> str:
    """Return a reviewed response using a new Client. See Client.ask for options.

    Use a separate state directory if another controller is running. Local discovery
    never contacts a cloud provider. PromptError identifies a stopped run.
    """
    with Client(state_dir) as client:
        return client.ask(
            prompt,
            worker=worker,
            files=files,
            project=project,
            sole_model=sole_model,
            check=check,
            format=format,
            max_calls=max_calls,
            deadline=deadline,
            allow_cloud=allow_cloud,
            documents=documents,
            plan=plan,
            preserve_recheck=preserve_recheck,
            protect_tree_recheck=protect_tree_recheck,
            paragraph_labels=paragraph_labels,
            shared_pool=shared_pool,
            project_tokenizer=project_tokenizer,
            router=router,
            page_data=page_data,
        )
