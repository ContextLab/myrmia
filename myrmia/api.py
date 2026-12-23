"""In-process interface to the same scheduler and checks as the board."""

from __future__ import annotations

import json
import math
import os
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from . import board, cloud, library, ssh, submission, project as projects
from .cli import default_state_dir
from .controller import Controller, parse_duration
from .demo import submit_demo
from .discovery import PassageIndex
from .documents import DocumentOptions
from .routing import Router
from .store import Store
from .workers import WorkerRequest, WorkerResult

OLLAMA = "http://127.0.0.1:11434/v1"
LM_STUDIO = "http://127.0.0.1:1234/v1"


@dataclass(frozen=True)
class Job:
    """A text job for one registered worker.

    Supply a natural-language check, or set filename and put the expected
    file contents in check. Files maps basenames to UTF-8 text. Each subtask
    has a goal and check. Set max_calls or deadline to None for no limit.
    Remote jobs require explicit allow_cloud consent, including SSH.
    """

    goal: str
    worker: str
    check: str
    title: str = ""
    instructions: str = ""
    files: Mapping[str, str] = field(default_factory=dict)
    filename: str | None = None
    subtasks: Sequence[Mapping[str, str]] = ()
    max_calls: int | None = 8
    deadline: str | int | None = "10m"
    allow_cloud: bool = False
    documents: DocumentOptions = field(default_factory=DocumentOptions)
    project: str | os.PathLike | None = None
    draft_id: str | None = None
    sole_model: bool = False

    def _body(self):
        if self.max_calls is not None and type(self.max_calls) is not int:
            raise ValueError("max_calls must be an integer or None")
        if not isinstance(self.documents, DocumentOptions):
            raise TypeError("documents must be DocumentOptions")
        if any(
            not isinstance(v, str)
            for v in (self.goal, self.worker, self.check, self.title, self.instructions)
        ):
            raise TypeError("Use strings for job fields")
        if self.filename is not None and not isinstance(self.filename, str):
            raise TypeError("Use a string for the output filename")
        if not isinstance(self.subtasks, Sequence) or any(
            not isinstance(part, Mapping) for part in self.subtasks
        ):
            raise ValueError("Provide a sequence of subtask mappings")
        if not isinstance(self.files, Mapping) or any(
            not isinstance(v, str) for pair in self.files.items() for v in pair
        ):
            raise TypeError("Files must map names to text")
        return dict(
            goal=self.goal,
            draft_id=self.draft_id,
            sole_model=self.sole_model,
            worker=self.worker,
            title=self.title,
            check=self.check,
            instructions=self.instructions,
            files=[dict(name=k, content=v) for k, v in self.files.items()],
            filename=self.filename,
            mode="exact" if self.filename is not None else "review",
            subtasks=[dict(s) for s in self.subtasks],
            max_calls=self.max_calls,
            deadline=self.deadline,
            allow_cloud=self.allow_cloud,
        )


class Run:
    """A handle to a persisted run. Use Client.run to reopen it after a restart."""

    def __init__(self, client: Client, run_id: str):
        self._client = client
        self.id = run_id

    @property
    def status(self) -> str:
        """Current status, including running, completed, failed, halted or needs_test."""
        return self._client._store.get_run(self.id)["status"]

    def result_manifest(self) -> dict:
        """List recorded targets, root candidates and current publication for a linked run."""
        from . import results

        return results.read(self._client._store, self.id)

    def submission_trace(self) -> dict:
        """Return the local submission and call history for an ordinary request."""
        return self._client.trace(self.id)

    def snapshot(self) -> dict:
        """Read the run, tasks, attempts, guidance and chronological events as dictionaries."""
        state = self._client._store.snapshot(self.id)
        state["run"] = next(row for row in state.pop("runs") if row["id"] == self.id)
        state.pop("workers")
        return state

    def events(self, since: int = 0) -> list[dict]:
        """Return recorded events after this integer event ID, with decoded detail."""
        return [
            dict(e, detail=json.loads(e["detail"]))
            for e in self._client._store.list_events(self.id, since_id=since, limit=-1)
        ]

    def wait(self, timeout: float | None = None, *, only: bool = False) -> Run:
        """Drive queued runs until this one settles. Set only=True to step this run alone.

        A failed run returns its handle. Inspect status and snapshot for the reason.
        A background board keeps working after a wait timeout.
        """
        if timeout is not None and (not math.isfinite(timeout) or timeout < 0):
            raise ValueError("Use a nonnegative timeout")
        if only and not self._client._serving and self.status == "running":
            from . import allocation, submission

            store = self._client._store
            with store._lock:
                task = store.get_task(store.get_run(self.id)["root_task_id"])
                if task:
                    allocation.check_isolation(
                        submission.load(store, self.id), store.get_worker(task["worker_id"])
                    )
        end = None if timeout is None else time.monotonic() + timeout
        while self.status == "running":
            if end is not None and time.monotonic() >= end:
                raise TimeoutError(self.id)
            if not self._client._serving:
                with self._client._scheduler:
                    self._client._controller.tick(self.id if only else None)
            time.sleep(0.025)
        if self.status == "completed":
            self._client._controller.wait_for_cleanup(self.id, end)
        return self

    def lookup(
        self,
        query: str = "",
        *,
        kind: str = "source",
        node: str = "",
        scope: str = "",
        limit: int = 4,
        skip: int = 0,
        offset: int = 0,
        size: int = 1024,
    ) -> list[dict]:
        """Browse the document tree for this run.

        Search for a case-insensitive phrase in original sections (source), completed
        summaries (summary) or node labels (outline). Filter by node ID or by scope
        (section, chapter, file or collection). Skip matching rows to page through
        results, up to 12 per call. Set size to 64–1,024 UTF-8 bytes per page. Pass
        the returned next offset and node ID to continue. Source bytes are zero-based
        half-open ranges in the original file. Direct runs have no document tree.
        """
        return library.lookup(
            self._client._store,
            self.id,
            query,
            kind=kind,
            node=node,
            scope=scope,
            limit=limit,
            skip=skip,
            offset=offset,
            size=size,
        )

    def find_exact(self, query: str, *, ignore_ascii_case: bool = False):
        """Yield every literal match in the saved sources, independent of the reader."""
        from .exact import run_matches

        return run_matches(self._client._store, self.id, query, ignore_ascii_case=ignore_ascii_case)

    def scan(self, query="", *, kind="source", cursor=None, limit=8, max_pages=32):
        """Scan paged sources or accepted summaries. Repeat with cursor until complete."""
        from . import pages

        return pages.scan(
            self._client._store,
            self.id,
            query,
            kind=kind,
            cursor=cursor,
            limit=limit,
            max_pages=max_pages,
        )

    def trace(self, *, consumer=None, producer=None, after=0, limit=50):
        """Read historical input links by full task ID in either direction."""
        from . import pages

        return pages.trace(
            self._client._store,
            self.id,
            consumer=consumer,
            producer=producer,
            after=after,
            limit=limit,
        )

    def passage_index(self, *, section_bytes: int = 900, workers: int = 4) -> PassageIndex:
        """Rank passages from a saved document run, after verifying the original sections.

        This builds a fresh search index. It does not create tasks or charge calls
        against the run. Follow-up model calls use the callback you supply.
        """
        return PassageIndex(
            library.original_texts(self._client._store, self.id),
            section_bytes=section_bytes,
            workers=workers,
        )

    def artifacts(self, task: str | None = None) -> list[Path]:
        """Paths for the current completed task, defaulting to the root. Empty until done."""
        store = self._client._store
        with store.atomic():
            tid = task or store.get_run(self.id)["root_task_id"]
            row = store.get_task(tid)
            if not row or row["run_id"] != self.id:
                raise ValueError("Unknown task in this run")
            if row["status"] != "done":
                return []
            for e in reversed(self.events()):
                if e["task_id"] == tid and e["type"] == "artifact_published":
                    try:
                        return [self.file(name) for name in e["detail"]["files"]]
                    except (OSError, ValueError, RuntimeError):
                        if "manifest" in e["detail"]:
                            return []
                        raise
        return []

    def candidates(self) -> list[Path]:
        """Open saved versions separately, including failed and superseded work."""
        root = Path(self._client._store.state_dir, "runs", self.id, "versions")
        if self._client._store.has_submission(self.id):
            return [
                self.file(path)
                for item in self.submission_trace()["results"]
                if item["event"] == "artifact_version"
                for path in item["files"]
            ]
        if not root.is_dir():
            return []
        return [
            self.file(str(p.relative_to(root.parent)))
            for p in sorted(root.rglob("*"))
            if p.is_file() and not p.is_symlink()
        ]

    def file(self, relative: str) -> Path:
        """Resolve a saved input, version, check, blocker or published file from an event."""
        return board.artifact_path(
            self._client._store.state_dir, self.id, relative, store=self._client._store
        )

    def respond(
        self, question: str, reply: str, *, deny: bool = False, decision: str | None = None
    ) -> Run:
        """Answer a question or explicitly approve or revise without renewing limits.

        For permission use decision="approve". The reply is a local audit reason.
        For change use decision="revise" and supply the replacement instructions.
        For clarification omit decision. Use deny=True alone to stop any of these.
        """
        self._client._change(
            "respond", run_id=self.id, question=question, reply=reply, deny=deny, decision=decision
        )
        return self

    def guide(self, note: str, task: str | None = None) -> int:
        """Queue guidance for the owner or one task. Returns the guidance ID."""
        return self._client._change("guide", run_id=self.id, task_id=task, note=note)["guidance_id"]

    def halt(self, task: str | None = None) -> None:
        """Stop the run or one branch. In-flight calls can still incur charges."""
        self._client._controller.halt(self.id, task)

    def preview_resume(
        self,
        *,
        task: str | None = None,
        max_calls: int | None = 8,
        deadline: str | int | None = "10m",
    ) -> dict:
        """Project a replacement allowance without applying guidance or resuming."""
        if max_calls is not None and type(max_calls) is not int:
            raise ValueError("max_calls must be an integer or None")
        return self._client._change(
            "preview-resume", run_id=self.id, task_id=task, max_calls=max_calls, deadline=deadline
        )

    def resume(
        self,
        note: str = "",
        *,
        task: str | None = None,
        max_calls: int | None = 8,
        deadline: str | int | None = "10m",
        allow_cloud: bool = False,
        confirmation: dict | None = None,
    ) -> Run:
        """Replace unused calls and deadline. Pass preview_resume()['confirmation'] to reject a stale preview."""
        if max_calls is not None and type(max_calls) is not int:
            raise ValueError("max_calls must be an integer or None")
        self._client._change(
            "continue",
            run_id=self.id,
            task_id=task,
            note=note,
            max_calls=max_calls,
            deadline=deadline,
            allow_cloud=allow_cloud,
            confirmation=confirmation,
        )
        return self

    def retest(self, attempt: str, *, allow_cloud: bool = False) -> Run:
        """Run a browser agent on the pending version identified by test_requested."""
        self._client._controller.test_candidate(self.id, attempt, allow_cloud)
        return self

    def record_test(
        self, attempt: str, passed: bool | None, note: str, *, exports: Sequence[dict] = ()
    ) -> None:
        """Record manual browser evidence for this version. None records an observation."""
        self._client._controller.record_test(self.id, attempt, passed, note, list(exports))


class Client:
    """Own a local scheduler and SQLite store. Use as a context manager.

    Choose a private state directory. Defaults to MYRMIA_STATE or ~/.myrmia. Only one controller may own a directory. Work advances
    during step, Run.wait or a board session. Closing waits for outstanding work.
    """

    def __init__(
        self,
        state_dir: str | os.PathLike | None = None,
        *,
        max_workers: int = 4,
        repair_limit: int = 2,
        task_attempt_limit: int = 3,
        service_slots: int = 1,
    ):
        if any(
            type(v) is not int or v < minimum
            for v, minimum in [(max_workers, 1), (repair_limit, 0), (task_attempt_limit, 1)]
        ):
            raise ValueError("Invalid concurrency or retry limits")
        if type(service_slots) is not int or not 1 <= service_slots <= max_workers:
            raise ValueError("Service slots must be between one and max_workers")
        self._store = Store(Path(state_dir or default_state_dir()).expanduser())
        self._store.service_slots = service_slots
        try:
            self._controller = Controller(
                self._store,
                max_workers=max_workers,
                repair_limit=repair_limit,
                task_attempt_limit=task_attempt_limit,
            )
        except BaseException:
            self._store.close()
            raise
        self._closed = False
        self._serving = False
        self._scheduler = threading.Lock()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self) -> None:
        """Release the executor, controller lock and database. Safe to call twice."""
        if self._serving:
            raise RuntimeError("Exit the board context before closing the client")
        if not self._closed:
            reader = self._controller.readings
            with reader.lock:
                if reader.drivers:
                    raise RuntimeError("Stop active task queues before closing the client")
                reader.closing_work = True
                self._closed = True
            self._controller.close()
            self._store.close()

    def _change(self, action, **body):
        return board.change(self._controller, "/api/" + action, body)

    def step(self) -> bool:
        """Perform one scheduler pass and report whether work was dispatched."""
        with self._scheduler:
            return self._controller.tick()

    @contextmanager
    def board(self, port: int = 0):
        """Yield a local URL while serving the board and driving jobs in the background.

        Port zero asks the OS for a free port. Exit the context to stop the board.
        """
        if self._serving or self._closed:
            raise RuntimeError("Expected an open client without an active board")
        server, stop = board.make_server(self._controller, port=port)
        web = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})

        ticker = threading.Thread(target=board.tick_loop, args=(self.step, stop))
        self._serving = True
        web.start()
        ticker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            stop.set()
            server.shutdown()
            web.join()
            ticker.join()
            server.server_close()
            self._serving = False

    def run(self, run_id: str) -> Run:
        """Look up an existing run by ID. Unknown IDs raise KeyError."""
        if not self._store.get_run(run_id):
            raise KeyError(run_id)
        return Run(self, run_id)

    def submissions(self) -> list[dict]:
        """Include stopped requests and drafts that never became runs."""
        return submission.listing(self._store)

    def trace(self, key: str) -> dict:
        """Open private local evidence by submission or run ID."""
        s = submission.load(self._store, key)
        if s is None:
            raise ValueError("Unknown submission or legacy run")
        return s.trace()

    def usage(self, key: str, *, rates=None, retokenize=False) -> dict:
        """Total submission calls, including drafts and retries. Rates are USD per million tokens.

        Optional retokenization sends public replies to the matching loopback model.
        This estimates visible text separately from generation and framing.
        """
        from .usage import summarize

        return summarize(self.trace(key)["events"], rates=rates, retokenize=retokenize)

    def original(self, key: str, path: str) -> bytes:
        """Return archived input bytes for a relative name, even after restart."""
        s = submission.load(self._store, key)
        if s:
            for entry in s.originals:
                if path == entry["path"]:
                    return projects.read(s.root, entry)
        raise ValueError("Unknown submission input")

    def runs(self) -> list[dict]:
        """List runs in creation order, including limits, charges and errors."""
        return self._store.list_runs()

    @property
    def complete_reader(self):
        """Stage, preview, run and trace complete local document readings."""
        return self._controller.readings

    def stage_expression(
        self, documents, *, project, max_bits=4096, scratch_bytes=1 << 30, **options
    ):
        """Stage an exact integer expression split across adjacent documents."""
        from .task_fold import stage

        return stage(self, documents, project, max_bits, scratch_bytes, options)

    def stage_decision(self, parts, *, project, **options):
        """Plan a controlled decision from unordered questions and supporting text."""
        from .task_decision import stage

        return stage(self, parts, project=project, **options)

    def stage_query(self, goal, documents, *, project, **options):
        """Stage a formal goal or a controlled edition request over JSON fact arrays."""
        if type(goal) is str:
            from .task_edition import stage

            return stage(self.complete_reader, goal, documents, project=project, **options)
        from .task_query import instruction

        return self.stage_task(
            instruction(goal),
            documents,
            project=project,
            policy={"formal": "relations-1"},
            **options,
        )

    def stage_task(self, goal, documents, *, project, **options):
        """Stage a new task with complete, ordered inputs. No inference on upload."""
        return self.complete_reader.stage_task(goal, documents, project=project, **options)

    def task_graph(self, run, *, project):
        """Reopen an anchored task graph in this project."""
        return self.complete_reader.task_graph(run, project=project)

    def reading(self, *, paced: bool = False) -> Run:
        """Trace mentions of Dorothy across three Oz excerpts using offline Python readers."""
        return self.run(board.submit_reading(self._store, paced=paced))

    def freight(self, category: str = "B") -> Run:
        """Run the offline eight-part shipment example with class A or B in its glossary."""
        return self.run(board.freight.submit(self._controller, category)["run_id"])

    def feedback(
        self, *, worker: str | None = None, paced: bool = False, max_calls: int | None = 18
    ) -> Run:
        """Rank product fixes. Optionally assign comment classification to a local chat worker."""
        return self.run(board.feedback_run(self._store, worker, paced=paced, max_calls=max_calls))

    def demo(self, *, max_calls: int | None = 8, paced: bool = False) -> Run:
        """Queue the offline CSV repair scenario. Enable pacing to watch it on the board."""
        return self.run(submit_demo(self._store, paced=paced, max_calls=max_calls))

    def ask(
        self,
        prompt: str,
        *,
        worker: str | None = None,
        files: Mapping[str, str] | None = None,
        project: str | os.PathLike | None = None,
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
        """Plan, run and review a prompt. Return the accepted text or raise PromptError.

        Choose an enabled chat worker by ID or omit it for local discovery.
        Alternatively, pass a router to select from configured destinations.
        plan=False always wins over a route that allows planning. Remote
        workers require allow_cloud=True. Attach UTF-8 text by basename in files.
        An optional check replaces the suggested review criteria. Use format="html"
        for a browser-tested page or "text" for a plain response. Auto recognizes
        requests for a single HTML page or file. Set plan=False to skip decomposition.
        With preserve_recheck=True, a supported local text route can omit a
        discretionary draft to leave two calls for a possible repair and check.
        With protect_tree_recheck=True, a local document tree can limit optional
        planning to leave room for the same pair. Readers can use the spare calls.
        The time available for that pair is not guaranteed.
        Experimental paragraph_labels=True offers source line to paragraph ID
        matches on eligible sole-model local Qwen4 document answers and reviews.
        Labels use spare context only. See the prompt guide for limitations.
        With no document files and at least 12 calls, HTML planning can delegate
        up to three JavaScript functions. Supply page_data as a mapping of global
        variable names to JSON values for HTML without files. All values are
        embedded in the page. Browser review may transmit visible values to the worker.
        The call limit includes local OpenJev planning and any text draft. The deadline includes planning. Use project for a local directory
        with nested text and binary originals. None removes either limit.
        """
        from .prompt import complete

        return complete(
            self,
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

    def submit_prompt(
        self,
        prompt: str,
        *,
        worker: str | None = None,
        files: Mapping[str, str] | None = None,
        project: str | os.PathLike | None = None,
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
        shared_pool: bool = False,
        project_tokenizer: str | None = None,
        router: Router | None = None,
        page_data: dict[str, object] | None = None,
        confirm_delivery: bool = False,
    ) -> Run:
        """Plan an ordinary prompt and return its Run before executing the tasks.

        confirm_delivery pauses before planning with a DeliveryQuestion.

        Use wait() to drive the run or leave the board running. Discovery and
        planning are synchronous, share the submission limits and can fail
        before a Run exists. Inspect submissions() for these failures.
        """
        from .prompt import complete

        return complete(
            self,
            prompt,
            queue_only=True,
            confirm_delivery=confirm_delivery,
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
            shared_pool=shared_pool,
            project_tokenizer=project_tokenizer,
            router=router,
            page_data=page_data,
        )

    def respond_delivery(
        self,
        submission_id: str,
        question: str,
        paths: list[str] | None = None,
        *,
        deny: str | None = None,
    ) -> Run | None:
        """Choose new paths, [] for text, or deny with a reason and no paths."""
        from .delivery_choice import respond

        return respond(self, submission_id, question, paths, deny=deny)

    def draft(
        self,
        goal: str,
        worker: str,
        *,
        allow_cloud: bool = False,
        files=None,
        project=None,
        sole_model=False,
        max_calls=8,
        deadline="10m",
    ) -> dict:
        """Draft editable Job fields. Supply the same originals again when accepting."""
        fields = board.draft(
            self._controller,
            dict(
                worker=worker,
                goal=goal,
                allow_cloud=allow_cloud,
                attachments=[dict(name=k, content=v) for k, v in (files or {}).items()],
                trace=True,
                sole_model=sole_model,
                max_calls=max_calls,
                deadline=deadline,
            ),
            directory=project,
        )
        fields.pop("openjev", None)  # The board displays advice separately from Job fields.
        fields["draft_id"] = fields.pop("submission_id")
        fields.pop("planning_calls")
        fields.update(max_calls=max_calls, deadline=deadline, sole_model=sole_model)
        return fields

    def _prepare(self, job, preview):
        row = self._store.get_worker(job.worker)
        scripted = (
            row
            and row["kind"] == "scripted"
            and row["model"] in self._controller.scripted_responders
        )
        if scripted or (preview and submission.current.get() is not None):
            from . import allocation

            names = allocation.destinations(
                job.goal, job.instructions, None if job.filename else job.check
            )
            if allocation.grouped(names):
                raise ValueError("Use an ordinary chat worker for a file set")
            if job.project is not None:
                raise ValueError("Use an inference worker for project access")
            return board.submit(
                self._controller,
                job._body(),
                preview=preview,
                options=job.documents,
                scripted=scripted,
            )
        try:
            body = job._body()
        except (ValueError, TypeError):
            # Keep representable inputs when a field fails Python validation
            # before the board can accept a normalized Job body.
            options = {}
            for key in (
                "worker",
                "title",
                "check",
                "instructions",
                "filename",
                "subtasks",
                "max_calls",
                "deadline",
                "draft_id",
                "allow_cloud",
                "sole_model",
            ):
                value = getattr(job, key)
                try:
                    json.dumps(value, allow_nan=False)
                except (TypeError, ValueError, RecursionError):
                    continue
                options[key] = value
            with submission.intake(
                self._store,
                "preview" if preview else "submit",
                job.goal,
                has_project=job.project is not None,
                mode="exact" if job.filename is not None else "review",
                **board._context({}, job.documents),
                **options,
            ) as session:
                files = (
                    [
                        dict(name=k, content=v)
                        for k, v in job.files.items()
                        if isinstance(k, str) and isinstance(v, str)
                    ]
                    if isinstance(job.files, Mapping)
                    else []
                )
                board._capture(session, {}, files, job.project)
                raise
        return board.observed_submit(
            self._controller, body, preview=preview, directory=job.project, options=job.documents
        )

    def preview(self, job: Job) -> dict:
        """Estimate sections, merges, levels and minimum calls without inference."""
        return self._prepare(job, True)

    def submit(self, job: Job) -> Run:
        """Queue a job and return a handle. Call wait or start the board to drive it."""
        return self.run(self._prepare(job, False)["run_id"])

    def submit_plan(
        self,
        goal: str,
        plan: dict,
        *,
        max_calls: int | None = 8,
        deadline: str | int | None = "10m",
        cloud_budget: float = 0.0,
    ) -> Run:
        """Queue a trusted local task tree. Explicit paths and shell checks run as you.

        Supply root and tasks mappings as described in the task tree guide.
        Remote workers are excluded by the finite budget.
        """
        if not isinstance(plan, dict) or not plan.get("root") or cloud_budget is None:
            raise ValueError("Supply a root and a finite cloud budget")
        from .runs import validate_plan

        validate_plan(plan)
        return self.run(
            self._controller.submit(
                goal,
                plan=plan,
                max_calls=max_calls,
                deadline_s=parse_duration(deadline),
                cloud_budget=cloud_budget,
            )
        )

    def workers(self) -> list[dict]:
        """Return registered workers, including disabled rows and test results."""
        return self._store.list_workers()

    def scripted(self, name: str, responder: Callable[[WorkerRequest], str | WorkerResult]) -> str:
        """Register a trusted local callback. Rebind the same name on each new client.

        The callback receives a WorkerRequest and can write to its workspace.
        It may be called concurrently and should return text or WorkerResult.
        For exact checks, write the named file in the workspace. For section
        and merge tasks, return the summary text directly.
        """
        if not callable(responder) or not name.strip():
            raise ValueError("Provide a name and callback")
        wid = "scripted-" + name
        existing = self._store.get_worker(wid)
        if existing and (existing["kind"] != "scripted" or existing["model"] != wid):
            raise ValueError("Worker ID already registered")
        self._controller.scripted_responders[wid] = responder
        if existing:
            return wid
        return self._store.upsert_worker(wid, "scripted", name, model=wid, est_cost_per_call=0)

    def add_cli_worker(
        self, name: str, command: str, *, cost_per_call: float, tier: int = 3
    ) -> str:
        """Register a trusted command template for submit_plan.

        Templates accept {prompt}, {prompt_file} and {workspace}. Supply a
        known upper bound in dollars, zero for a free program. The program
        runs with your permissions and controls its own tools and billing.
        """
        if not name.strip() or not command.strip():
            raise ValueError("Provide a worker name and command")
        if type(tier) is not int or not 1 <= tier <= 99:
            raise ValueError("Choose a tier from 1 to 99")
        if type(cost_per_call) not in (int, float):
            raise ValueError("Specify the maximum command cost per call")
        wid = "cli-" + name
        with self._store.atomic():
            if self._store.get_worker(wid):
                raise ValueError("Worker ID already registered")
            return self._store.upsert_worker(
                wid, "cli", name, cmd_template=command, tier=tier, est_cost_per_call=cost_per_call
            )

    def add_worker(
        self,
        model: str,
        *,
        endpoint: str | None = None,
        provider: str | None = None,
        source: str = "env",
        tier: int = 3,
        reasoning: str | int | None = None,
        ollama: bool = False,
    ) -> str:
        """Register a model and return its worker ID. Local defaults to Ollama.

        Use provider for cloud models, ssh or hf-endpoint. Only local and
        external servers accept endpoint. Use env, keychain or existing for source.
        Set ollama=True for a dedicated loopback port with one loaded model.
        """
        if type(ollama) is not bool:
            raise TypeError("ollama must be boolean")
        if ollama and (source != "env" or provider is not None or not endpoint):
            raise ValueError("Explicit Ollama requires a local endpoint without credentials")
        with self._store.atomic():
            wid = self._change(
                "workers",
                model=model,
                tier=tier,
                ollama=ollama,
                **_destination(endpoint, provider, source),
            )["id"]
            if reasoning is not None:
                self._store.set_reasoning(wid, reasoning)
            return wid

    def configure_worker(
        self,
        worker: str,
        *,
        enabled: bool | None = None,
        tier: int | None = None,
        reasoning: str | int | None = None,
    ) -> None:
        """Change enabled status, tier (1 to 99) or supported local Qwen4 reasoning settings."""
        if enabled is not None and type(enabled) is not bool:
            raise TypeError("enabled must be boolean")
        with self._store.atomic():
            if reasoning is not None:
                self._store.set_reasoning(worker, reasoning)
            if tier is not None:
                self._change("tier", id=worker, tier=tier)
            if enabled is not None:
                self._change("enable", id=worker, enabled=enabled)

    def test_worker(self, worker: str, *, allow_cloud: bool = False) -> dict:
        """Send a short prompt to a registered model and record its response."""
        return self._change("test", id=worker, allow_cloud=allow_cloud)

    def providers(self) -> list[dict]:
        """List provider metadata and available credential sources without keys."""
        return cloud.catalog()

    def save_key(self, provider: str, key: str, *, replace: bool = False) -> None:
        """Save a provider key to the macOS Keychain. Explicitly opt in to replacement."""
        cloud.save_key(provider, key, replace)

    def connect(self, address: str, *, setup: bool = False, password: str | None = None) -> dict:
        """Inspect SSH services and caches. Setup provisions the per-user runtime.

        Retry password_required with a password from a private prompt.
        SSH connections are process-wide. Use disconnect to end them.
        """
        return self._change("ssh", endpoint=address, setup=setup, password=password)

    def disconnect(self) -> None:
        """Close all password-authenticated SSH sessions in this process."""
        ssh.close_sessions()

    def discover(
        self, *, endpoint: str | None = None, provider: str | None = None, source: str = "env"
    ) -> list[str]:
        """List served models from an endpoint or provider. Defaults to local Ollama."""
        return self._change("discover", **_destination(endpoint, provider, source))["models"]

    def search(self, query: str, *, endpoint: str = OLLAMA) -> dict:
        """Search the live registry and return available models and measured hardware."""
        return self._change("model-search", query=query, **_target(endpoint))

    def install(
        self, model: str, *, endpoint: str = OLLAMA, confirm: bool = False, test_only: bool = False
    ) -> dict:
        """Download a fitting model with explicit confirmation. SSH also tests inference."""
        return self._change(
            "install", model=model, confirm=confirm, testOnly=test_only, **_target(endpoint)
        )

    def download_status(self, job: str) -> dict:
        """Poll an LM Studio model download by job ID."""
        if not job:
            raise ValueError("Specify the LM Studio job ID")
        return self._change("install", job=job, **_target(LM_STUDIO))


def _destination(endpoint, provider, source):
    if provider is None:
        return dict(endpoint=endpoint or OLLAMA)
    if provider in ("ssh", "hf-endpoint"):
        if not endpoint:
            raise ValueError("Specify the server endpoint")
        return dict(provider=provider, endpoint=endpoint, source=source)
    if provider not in cloud.PROVIDERS or endpoint is not None:
        raise ValueError("Choose a supported provider without an endpoint override")
    return dict(provider=provider, source=source)


def _target(endpoint):
    if endpoint.startswith("ssh://"):
        return dict(service="ssh", endpoint=endpoint)
    url = board.local_endpoint(endpoint)
    return dict(service=url.split(":")[-1].split("/")[0], endpoint=url)
