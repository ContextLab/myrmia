# Designing a job in Python

Start with the smallest plan that can pass your check. Use `client.feedback()` to run [Feedback triage](board.md#inside-feedback-triage) offline, or design a job of your own. The [task harness](harness.md#task-harness) shows when each worker receives its inputs.

To inspect a saved submission, [walk through its calls on the board](board.md#walk-through-a-submission). Start with the original request and follow the messages, tool results and decisions in order.

| What needs dividing? | How to express it |
| --- | --- |
| Nothing | Submit a `Job` for a single worker. |
| Independent questions | Inspect `client.draft(goal, worker)`, then pass the edited `subtasks` to `Job`. |
| Work across different agents | Use `client.submit_plan` to assign workers and nest child tasks. |
| Long text | Pass `files` to `Job`. The [document harness](harness.md#document-harness) adds sections and merge levels when needed. |
| Both questions and text | Use `files` and `subtasks` together to [share one digest](tutorials.md#5-answer-two-questions-from-one-digest). |

## Choose the controller

Use `with Client(folder) as client` to manage jobs in one folder. When a Job fails validation, use the exception’s `submission_id` to inspect saved fields and valid inputs, including after an invalid call limit. Only one client or board process can use it at a time. Closing the client waits for outstanding calls. A guidance note that would reopen a completed assignment must leave enough calls for the revision and all remaining checks, even while other assignments are running. A replacement keeps its share of the budget while an older request is in flight. A change to the parent’s instructions also covers active children that need to restart. A superseded question cannot pause the revised task. If the revision cannot fit, the earlier result stays in place. After a crash during a known free local request, Myrmia counts the interrupted call and stops with an unknown outcome. An explicit resume must pass the normal server occupancy check before another send. If the controller stopped after recording a failure and before saving a retry decision, reopening keeps the failure until explicit continuation. Unresolved paid dispatches still block continuation. Reopen a job by ID with `client.run`, as in the [continuation example](tutorials.md#7-reuse-work-after-a-stop).

`client.submit(job)` returns a `Run`. To advance all active jobs, call `run.wait()`, call `client.step()` periodically, or start the board with `with client.board() as url`.

After a run completes, `run.wait(timeout)` also waits for that run’s local workers to finish cleanup. The same timeout covers both steps. A timeout raises `TimeoutError` and leaves work running. You can call `wait` again before resuming. A finished worker awaiting removal from the scheduler no longer blocks `resume`.

## Job fields

| Field | Meaning |
| --- | --- |
| `goal`, `worker`, `check` | Required task text, registered worker ID and acceptance criterion. |
| `title`, `instructions` | Optional display title and additional instructions appended to the goal. |
| `files` | Mapping of unique basenames to UTF-8 strings, up to 12 MB combined. Read paths explicitly with `Path.read_text`. |
| `project` | A local directory of regular files instead of `files`. See [project intake](prompt.md#give-it-a-project-folder). |
| `sole_model` | Skip optional advice and require the selected response model ID. Also set this on `Client.draft` when drafting the job. |
| `draft_id` | Links a draft once to the accepted job. Keep the original goal, worker and input bytes. |
| `filename` | Set for exact checking. Then `check` is the expected text. Choose a separate, visible output outside the reserved `child-` prefix. |
| `subtasks` | Up to 12 dictionaries, each with a goal and check. The owner receives the checked outputs. Use text handoffs for model subtasks. A recognized request for a separate file or application in a subtask stops before dispatch. |
| `documents` | A `DocumentOptions` instance for [hierarchical reading](document-processing.md). Use the actual loaded context if overriding detection. |
| `max_calls`, `deadline` | Default 8 calls and 10 minutes. Set either to `None` to remove that limit. Use seconds or a duration like `1h30m`. |
| `allow_cloud` | Required for remote jobs including SSH. Authorizes sharing and potential costs without a dollar cap. |

For local Qwen4, see [Ollama file verification](prompt.md#local-ollama-file-reviews) and [GGUF reasoning allowances](prompt.md#loopback-gguf-controls). Scripted acceptance checks should follow the [text verdict format](checks.md#exact-files-and-agent-review).

Use `client.draft(goal, worker)` for suggested fields, then review them before constructing `Job(goal, worker, **fields)`. Call `client.preview(job)` for `sections`, `merges`, `levels` and `minimum`. Preview can inspect serving metadata. It makes no inference calls. The estimate includes linked draft calls and excludes future retries and tool rounds. For a project, pass the same `project` argument to both `client.draft` and `Job`. Use the same `files` on both calls for text attachments. The draft returns a `draft_id` and the original limits. The deadline continues during review.

`client.submissions()` lists recent requests first. Pass an ID or linked Run ID to `client.trace(key)` to inspect the private record or `client.original(key, relative_path)` to retrieve an original as bytes. An intake exception can expose `submission_id` even when no Run exists. For a linked job use `run.submission_trace()`. The established `run.trace()` still returns document input links. Older and scripted runs without submission records keep their original snapshots.

Save the return value or public exception first if you need to compare what the caller saw with later records. In the trace, match each send and receipt by call ID. A workspace command can spend another call on the same attempt. Check the next payload to see which source text was actually supplied. A file in the archive alone does not establish that a worker saw it. Compare a reviewer’s words with the recorded check and the current publication before counting a success. Keep private traces local because they can contain file contents.

## Queue a prompt and reopen it

`run = client.submit_prompt(goal, worker=worker, project=folder)` takes the same prompt options as `client.ask`. Intake and planning are synchronous. Keep `run.id` to reopen with `client.run(run_id)`. A board session or `run.wait()` drives the queue. Without a background board, `run.wait(only=True)` steps just this run and can stop if an earlier timed job still needs the queue, even on another endpoint. Use `run.halt()` to stop it. For a failure before a Run exists, inspect `client.submissions()` and `client.trace(submission_id)`.

A returned Run can have `run.status == "failed"` even when Python raises no exception. Check `run.result_manifest()` for a current publication. For a queued prompt, inspect `client.trace(run.id)` and read the run’s error, pending decisions and check events. A reviewer may write PASS while the controller records NO VERDICT if the required evidence is missing or malformed. A saved candidate is still a draft.

### Save one text file

Use `submit_prompt` with automatic format for a named text result. Keep the input directory separate from the state directory. Use `project="inputs"` for a directory. For [individual documents](prompt.md#ask-for-a-named-text-file) use a text mapping. Replace the goal in the example with `"Write result.txt with the color from paint.txt."` and add `files={"paint.txt": "blue\n"}` to that call. Check the manifest for `result.txt` in this case. This example assumes a local chat worker registered as `local` in `state`, as in the [CLI example](cli.md#save-one-text-file).

```python
from myrmia import Client

with Client("state") as client:
    run = client.submit_prompt(
        "Save status.txt with the color blue.",
        worker="local",
        sole_model=True,
    )
    print(run.id)
    run.wait(only=True)
    print(run.status)
```

To inspect the result later, even after using the CLI, open the same state directory. Replace the ID with your run or submission ID. Wait for all jobs there to finish or stop and close the board first. This example submits no new request. Opening a client can reconcile interrupted work, including pending checks.

```python
from hashlib import sha256
from myrmia import Client

with Client("state") as client:
    record = client.trace("RUN_OR_SUBMISSION_ID")
    print(record["request"]["goal"], record["balance"])
    print(record["run"]["status"] if record["run"] else record["status"])
    for event in record["events"]:
        if event["kind"] == "error":
            print(event["data"])
    manifest = record["result_manifest"]
    for item in manifest["items"]:
        print(item["target"], item["status"], item["path"])
    publication = manifest["publication"]
    if publication and publication["current"]:
        run = client.run(record["run_id"])
        for name in publication["files"]:
            data = run.file(name).read_bytes()
            print(name, len(data), sha256(data).hexdigest())
            print(data.decode("utf-8"))
    else:
        print("No current publication")
```

Look for the exact relative target (here, `status.txt`) with status `published`. Use the full stored path, such as `artifacts/att-123/status.txt`, with `run.file`. A published `response.txt` or `notes/status.txt` would miss the requested path. Check the contents separately. For an original input use `client.original(record["id"], "station.txt")` inside the client block, replacing the filename with its relative path. An intake failure can have an ID but no stored input bytes or run. For non-text results, skip the text decoding step.

### Confirm delivery before planning

The [optional delivery question](prompt.md#confirm-the-destinations-before-planning) is a harness decision before a run exists. Use the worker registered in the same state. This example assumes a worker ID of `local`.

```python
from myrmia import Client, DeliveryQuestion

with Client("state") as client:
    try:
        client.submit_prompt(
            "Save the color blue in Front desk.txt.",
            worker="local", sole_model=True, confirm_delivery=True,
        )
    except DeliveryQuestion as pending:
        sid = pending.submission_id
        print(sid, pending.question)
```

Read the original prompt, source list and tentative names. If you want that exact output, reopen the same state with the submission ID. Use the owning client instead if you already have a board running in it.

```python
with Client("state") as client:
    question, = client.trace(sid)["pending"]
    run = client.respond_delivery(sid, question["id"], ["Front desk.txt"])
    run.wait()
    print(run.status, run.result_manifest())
```

Choose `[]` for a text answer alone. To stop instead, use `client.respond_delivery(sid, question["id"], deny="Stop here")`, which returns `None`. Keep the submission ID if planning fails after acceptance. It preserves the exact decision and any calls. Invalid choices can be corrected while pending. Expiry prevents acceptance, and the original limit stays in force after restart. Use `Run.respond` for later worker questions.

### Answer a pending question

A worker can stop the run to ask you for a decision. Inspect the exact question, its task and version before replying. A blocking `ask` raises `PromptError`. Reopen the same run with `client.run(run_id)` or keep the handle from `submit_prompt`.

```python
pending = run.submission_trace()["pending"]
for q in pending:
    print(q["id"], q.get("decision_kind", "clarification"), q["version"])
    print(q["scope"], q["question"])
```

Choose **one** response for the displayed ID. These examples illustrate different questions.

| Decision | Example |
| --- | --- |
| Clarification | `run.respond(q["id"], "Use the fiscal year ending June 30.")` |
| Permission | `run.respond(q["id"], "Monthly totals are fine.", decision="approve")` |
| Changed brief | `run.respond(q["id"], "Summarize by month.", decision="revise")` |
| Decline any question | `run.respond(q["id"], "Keep the rows separate.", deny=True)` |

Supply 1 to 3,000 characters. An approval records the reason locally. The worker sees consent only for the quoted step. Put new instructions in a change response, never in an approval reason. Declining stops the run permanently. See [how decisions are scoped](prompt.md#when-a-worker-asks-you).

Call `run.wait()` after answering. The original stop remains in the trace and an answer opens a separate interactive segment. Stale IDs, mismatched actions and incompatible changes are rejected. If the remaining budget cannot cover the work, the question stays open. You may still deny it. A deliberate `run.resume(max_calls=4, deadline="2m")` replaces unused capacity with four calls and sets a deadline two minutes from confirmation. Omit guidance while a question is pending. A restart or extension alone never answers it.

For the local llama-server project option, see [Count project tokens locally](prompt.md#count-project-tokens-locally). The option is saved with the submission and checked again on continuation.

### Preview a continuation

For a stopped run, check the allowance before granting it. Suppose a submission started with 16 calls, spent one on planning and two on execution. Four calls from now will set the run ceiling to six and the submission ceiling to seven. The 13 unused calls from the old limit expire on confirmation. The proposed deadline is an estimate until then.

```python
limits = dict(max_calls=4, deadline="2m")
view = run.preview_resume(**limits)
print(view["current"], view["submission_ceiling"], view["estimated_expiry"])
```

If you choose to proceed, use the same limits and pass the confirmation record to detect stale state. For example, on a completed local run you could ask for a revision.

```python
run.resume("Show the calculations.", **limits, confirmation=view["confirmation"])
```

For a pending question, omit the note and use `run.respond` separately. Pass `None` for an unlimited call or time allowance. A preview grants no permission and cannot guarantee that a revision fits. Existing spending restrictions and approval rules still apply. Passing explicit limits to `run.resume` directly remains supported.

For a linked submission, `run.submission_trace()["segments"]` groups recorded sends by their original dispatch, including calls that settled after guidance. Match the call IDs to replies in `events`. The segments exclude canceled send attempts marked `not_sent`. Each extension, reply or public guidance action has a boundary in `run_events`. A renewal can precede an answer without sending any calls. An older renewal without saved boundaries leaves attribution unknown. Older records may lack interactive boundaries. The balance reports the first ceiling and the current one. The preview also reports the effective ceiling at handoff after any draft reduction.

### Request several files

Use a chat worker that accepts native file tools. With a registered worker ID and a folder of source material, try this request.

```python
run = client.submit_prompt(
    "Use orders.csv to calculate totals by region. Write report.md and tables/totals.csv.",
    worker=worker,
    project=folder,
    sole_model=True,
)
print(run.id)
run.wait(only=True)
print(run.status)
for path in run.artifacts():
    print(path, path.stat().st_size)
```

Give an explicit list of new relative paths. Quote names with spaces. The grouped route handles several names or one nested path ending in `.txt`, `.md`, `.csv`, `.tsv`, `.json`, `.xml`, `.py`, `.css` or `.js`. Use automatic format and an optional `project` directory. Keep new names distinct from each other and all inputs. The document tree for `files`, local project token counting, exact checks, in-place changes, patches, pages and binary outputs use other routes. A single flat name can use a checked text reply. Synchronous `ask` returns a string and cannot deliver a group.

The final worker must write all members together, acknowledge the result and pass one review covering every file. Allow at least three calls plus any planning, required reads and two calls per reviewed subtask. Myrmia may choose one writer. Each child supplies analysis to the writer. A refusal of native tools stops the attempt. If the acknowledgement would overflow the context, Myrmia can omit older read exchanges from that call. It keeps the complete write group and tool replies together. Look for `ack_context` on the recorded send or stop. A group that still cannot fit remains unpublished. Inspect the recorded paths before relying on a result. Free text can leave a destination unrecognized.

### Check what a run delivered

Use a linked Run from an ordinary submission. Reopen it with `client.run(run_id)` in the original state directory. This reads the saved record without launching another attempt.

```python
report = run.result_manifest()
print(report["run_status"])
for item in report["items"]:
    print(item["description"], item["target"], item["status"])
if report["publication"]:
    for path in report["publication"]["files"]:
        print(run.file(path))
```

When a request names several files explicitly, Myrmia records recognized destinations in first-mention order. For example, a stopped request to write `a/report.md` and `b/report.md` can show two `not_started` items even if it stops during intake. A recorded target describes a request. Use only file references supplied by a saved version.

The version 1 manifest lists the output requirements Myrmia recorded. `contract_recorded` is false when none were saved. The `items` list can include a source edit and its named output pointing to the same file. `source` is the input path and `target` is the requested result path. Use `publication.files` for the complete current set, including additional files. Each candidate contains an attempt ID in `version` and its own list of files. A previously published version can still have a candidate copy. Check `candidate_versions` to see which root attempts saved a matching path.

| Item status | What the record establishes |
| --- | --- |
| `published` | The latest root publication on a completed run includes the target path. |
| `candidate_only` | A saved root version includes the path and no current publication includes it. |
| `missing` | Neither a current publication nor a saved root candidate includes the path. |
| `not_started` | A requirement was recorded before a run existed. |
| `unassessed` | The recorded requirement has no bound path to compare. |

The manifest uses committed records. For grouped deliveries Myrmia also checks every published path and byte against the reviewed version. A missing or changed file removes the entire group from current downloads. Older publications may have no byte checks. Review requires a matching quotation from each file. It cannot prove that the contents are correct or that generated code runs. The overall `fulfillment` remains `unassessed`. Reopening completed work clears the current publication until it finishes again. Use `client.trace(submission_id)["result_manifest"]` after an intake error. Older runs with no linked submission keep their file APIs.

`run.candidates()` lists saved versions, including failed ones. `run.artifacts()` returns the current accepted files only. Review the checks and delivery separately. See [budget accounting](prompt.md#how-the-budget-works).

## Task trees and callbacks

Use `client.submit_plan` for a trusted **local** plan. Give it one `root` and a list of `tasks`. Each step can have the following fields.

| Field | What to supply |
| --- | --- |
| `id` or `title`, `goal` | A unique name and instructions. |
| `worker` | A [saved worker ID](workers.md#how-myrmia-chooses-a-worker). Set it on each step to control who runs it. |
| `children` | Ordered list of task IDs. Each child appears once. Every task must connect to the root without a cycle. |
| `inputs` | Paths to copy into this step. Explicit plans skip automatic document splitting. |
| `check`, `expected` or `check_cmd` | Review instructions, a mapping with `name` and `content`, or a trusted shell command that exits zero on success. Omit all three to skip verification. |
| `repair` | One corrective task with a title and goal. You can also give it a worker and a check. |

For a trusted external program, use `client.add_cli_worker(name, command, cost_per_call=...)` with a command template as in the [CLI reference](cli.md). Supply the maximum cost in dollars for each call, using zero only for free programs. Pin the returned ID in a plan. A finite budget uses the cost you supply. It cannot enforce the external program’s billing or permissions.

Register a trusted Python function with `client.scripted(name, responder)`. It can run concurrently. Return a string or `WorkerResult`. For a named file check write the file in `request.workspace`. If no files change, the returned text is normally saved as `response.txt`. Section and merge calls use returned text directly. For a rubric, the same callback also receives a separate acceptance prompt and must return a verdict. Rebind callbacks by name after restart before advancing their jobs. Only registry metadata persists.

## Search the original documents

When a long job creates a reading tree, you can search it from a `Run` handle. In the [Oz example](tutorials.md#9-trace-a-relationship-across-the-oz-novels), the digest preserves the subject but loses the names.

- Find the girl’s name in completed chapter summaries with `run.lookup("Munchkin girl named", kind="summary", scope="chapter")`.
- Search for `run.lookup("I married")` and check which result comes from the chapter where she mentions her husband. Each row includes a source label, node ID and byte range in the normalized file. Overlap can return the same line twice.

- Inspect the tree with `run.lookup(kind="outline")`. Pass `skip` to page through matches. If a text result has a nonempty `next` offset, use `run.lookup(node=row["node"], offset=row["next"])` for the next page of that source. Include `kind="summary"` when paging through a summary.

A running Python worker can use `request.lookup` with the same arguments when it is available. Jobs that fit directly have no reading tree. See [document processing](document-processing.md) for how the tree is built.

## Read and revise results

- `run.status` is one of `running`, `completed`, `halted`, `failed` or `needs_test`. A wait timeout raises `TimeoutError` without halting work. An ordinary failure returns the handle. Inspect `run.snapshot()["run"]["error"]`.
- `snapshot()` includes the run row plus tasks, attempts, events and guidance. The run row includes `root_task_id`, `calls_made`, `calls_reserved`, `budget_charged` and the absolute deadline. Stored event details are JSON strings. For decoded dictionaries use `run.events(since=last_id)`, ordered by increasing event ID.
- `run.artifacts()` lists paths for the completed owner. Pass a full task ID for one child. For an earlier candidate or its evidence pass a relative path from a check event to `run.file`. Copy files elsewhere before deleting temporary state.
- `run.guide(note, task=...)` queues guidance. `run.halt()` stops dispatch. `run.resume(note, task=..., max_calls=..., deadline=...)` replaces unused calls and the prior deadline and revisits consumers of changed results. Continuation requires enabled, pinned model or scripted workers for all reopened tasks. Start a new plan for shell checks, CLI workers or unpinned tasks. Reauthorize remote work explicitly. Use the latest `test_requested` event’s attempt field with `run.retest` or `run.record_test` for pending browser checks.

See the [generated API](api.rst) for full signatures.

### Reading a grouped verdict

The grouped checker can approve with `PASS` and a JSON object of literal excerpts keyed by path, or reject with `FAIL` and a reason. New checks allow a space, tab or line break after the status. A conflicting status, missing reason, incorrect quotation or unsupported verdict leaves the files unpublished. Check the raw reply in the submission trace to distinguish an incorrect judgement from an unusable response. A negative review can cause a repair within the remaining allowance. Review feedback can itself be wrong.

Myrmia binds the parser version to the recorded `file_review` event. A restart uses that same version. Older unversioned checks still require the original literal space. An unknown version cannot approve a file set.
