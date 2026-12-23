# Use Myrmia like a model

Call `myrmia.ask` to get a checked answer as a string. Myrmia can divide the work and review the results. Open the run on the board to see each step.

To inspect a saved submission, [walk through its calls on the board](board.md#walk-through-a-submission). Start with the original request and follow the messages, tool results and decisions in order.

## Get your first answer

[Install Myrmia](install.md) and start a [local chat model](workers.md#find-local-models).

**Optional planning helper.** Ordinary prompts use installed weights only. With local Ollama, `myrmia openjev install` can download [OpenJev Flash 9B](routing.md#openjev-flash) (5.6 GB, [CC BY-NC 4.0](https://huggingface.co/openjev/OpenJev-Flash-9B-GGUF)). It helps with planning and leaves your chat worker unchanged. To opt out, run `export MYRMIA_OPENJEV=off` before starting Myrmia.

Try a question with a known answer.

```sh
myrmia ask "Return only the uppercase initials of Botanical Atlas. Omit punctuation."
```

The expected output is `BA`. Try the same request in Python.

```python
from myrmia import ask

answer = ask("Return only the uppercase initials of Botanical Atlas. Omit punctuation.")
assert answer.strip() == "BA", answer
```

[Choose a default local model](workers.md#how-myrmia-chooses-a-worker), pass a saved ID as `worker=` or [use a router](routing.md) to choose by prompt. For a remote worker, also set `allow_cloud=True` to authorize sharing data and possible charges.

## Give it a file

Use `Client.ask` inside an existing client. The same client can serve the board while you call it. Here the two files use different units. Check the conversion independently.

```python
from myrmia import Client

with Client() as client:
    answer = client.ask(
        "Which site responded faster and by how many milliseconds?",
        files={"north.txt": "North: 1.5 s", "south.txt": "South: 950 ms"},
        check="State the faster site and the gap in milliseconds. Show the conversion.",
    )
    print(answer)
    assert "south" in answer.lower() and "550" in answer
```

North took 1,500 ms. South was 550 ms faster. Change the second measurement and verify the result again. [Large inputs](document-processing.md) use the same reading tree as jobs on the board. Supply text by basename. Reserve `response.txt` for the answer, `index.html` for a page and `child-` prefixes for handoffs.

When the planner splits a request, the parent and its subtasks can receive the same summary. Two matching answers may come from one passage. The parent is asked to check repeated claims. In an ordinary reading tree, Myrmia uses your question and acceptance criteria to select excerpts. It keeps its own instructions for combining the answers out of that search. In the recorded messages, look for **No original excerpts were selected** when an automatic split passes along notes without matching excerpts. The notes can still be wrong.

### What the planner sees

For a large attachment, open **Inputs** on the first planner call. Find the file list and its samples in the user message. A sample starting at zero with `next` set to `null` contains the full file. A number gives the next byte offset. A listed file can have no sample. The model can request more pages while it has calls left.

For automatic planning with a section reading pass, Myrmia can show all attached text up front if the complete list and samples take at most 24,000 UTF-8 bytes in JSON. This requires a measured local model with no per-call charge, no credentials and ample spare context. The planner must have at least 159,168 positions available after initial allowances. For larger inputs Myrmia fits an excerpt within the ordinary 3,500-byte inventory, accounting for escaped characters. Selected subsets, project folders and paid services keep their usual previews.

Showing more text can slow down repeated calls. The section readers still have their own work. The planner can leave open questions for them. On its last available call it must return a plan. If Myrmia still cannot tell what to deliver, it can stop before starting any reader. You can see that stop under **Changes** even when the call balance shows a reserve for later work.

### Request a JSON answer for a large document

For an automatic text answer, put a simple format instruction in its own final paragraph.

```text
Which station had the most observations and how many did it record?

Return one JSON object with "station" and "count".
```

When a large attachment needs a tree of readers, Myrmia can check the final draft before it spends a model call on review. It recognizes a narrow set of requests for one JSON object or array. A quoted list of required keys is optional. Duplicate keys, missing required keys or surrounding Markdown can trigger a correction. A model still needs to check the answer. The local check does not evaluate the field values, their types or their support in the source.

If the local check fails, Myrmia releases the reserved review call. A correction and a new review need two available calls and enough time. A stopped request waits for you to resume it. Review the [actual prompts and decisions](board.md#walk-through-a-submission) before extending the budget. Extra evidence from a writer lookup may be missing from the reviewer's prompt. This automatic check skips explicit checks, named outputs and revised instructions. Complex or ambiguous wording can go straight to model review.

In a later trial on six new QASPER training papers, one revision fixed the JSON but still cited a nonexistent paragraph. The reviewer replied with an answer and gave no verdict. The caller got `PromptError`. Check the evidence IDs in the original file even when the draft is valid JSON.

## Ask for a named text file

For a reviewed answer in chat, use `ask`. For a new file with a specific name, use [queued Python](python.md#save-one-text-file) or [the queued CLI](cli.md#save-one-text-file). Keep automatic format. Give a direct instruction such as “Save status.txt with the color blue.” Check the recorded paths even when you wanted only a reply. Myrmia can miss an indirect request and assign `response.txt`. It can also treat a question, an example or a withdrawn instruction as a request to create a file. Inspect `myrmia --state-dir state results RUN_ID` (using your state directory) or the Python result manifest to see the targets and whether anything was published.

For individual text attachments use `files=` or `--input` with a direct order such as “Write result.txt with the color from paint.txt.” Put a single new basename after Write, Save, Create or Make. Leave out quotes, directories and leading `./`. Give the name once in the original request. State the content after “with”, “using”, “from”, “for”, “containing” or “based on”. You can also give a short description and a source comparison, such as “Write notice.txt as a short note. Compare timetable.txt with bulletin.txt. Include the revised times.” Keep separate review criteria focused on the answer, such as “Verify the time against bulletin.txt.”

Myrmia checks the wording before it routes a recognized single output with attachments. It can stop if it detects a second task, a request to edit a source or a condition on when to act. It can also misunderstand ordinary language. For example, “Omit duplicates” and “with the number of business days” have stopped otherwise valid requests. A stop at this step uses no model calls. A missed name can still produce `response.txt`. Check the saved request and actual output paths before increasing the call budget.

The [two-operator test](https://github.com/ContextLab/myrmia/blob/task-object-verification/plans/allocation/operator-return/live.md) illustrates how the input method can affect delivery. In [offline tests of the wording check](https://github.com/ContextLab/myrmia/blob/task-object-verification/plans/allocation/attachment-intent/README.md) the current check assigned none of ten requested names on a fresh set of garden requests, even though it detected nine. A correct assignment still requires a model to produce a correct file and pass review.

[Large attachments](document-processing.md) may require readers and merges before writing and checking the file. Allow enough calls for that work. For directory sources use `project` or `--project` instead. Keep the state directory outside the sources. Myrmia saves the result in its own state. [Download it from the board](board.md#find-the-delivered-files) or reopen the saved version in Python.

If Myrmia stops, check for a pending question before retrying. A writer can ask for permission even when you requested the file explicitly. Open the submission to inspect the question, available drafts and published files. A scratchpad note containing the right answer does not deliver a file. In a [paired test of writer instructions](https://github.com/ContextLab/myrmia/blob/task-object-verification/plans/allocation/writer-handoff/results.md), Myrmia recorded unnecessary questions on five of sixteen actionable requests with the revised wording and one with the original. The experimental instructions remain disabled.

A named reply can create an internal draft without calling a write tool. A failed review can leave that draft in the run history even if nothing was published. The [permission experiment](https://github.com/ContextLab/myrmia/blob/task-object-verification/plans/allocation/permission/results.md) missed a withdrawal and blocked two requested files, so automatic delivery still uses the original policy. For an explicit delivery decision with directory sources see the delivery question below.

### Confirm the destinations before planning

If the request mentions several files or contains a name Myrmia could misunderstand, use the optional **delivery question**. Myrmia stores your original request and text project, then stops before the first call. One answer tells the harness which new files to deliver. The harness still writes every worker prompt. It can ask about other missing information later.

Use [the CLI](cli.md#confirm-delivery-before-planning) or [Python](python.md#confirm-delivery-before-planning). Choose an explicit local chat worker in sole-model mode, queued automatic planning and finite call and time limits. Use a project directory for text sources. Leave individual attachments, custom checks, page generation, edits, routing and other experiments off. This choice is experimental. Ordinary prompts work as before.

Read the request and supplied filenames carefully. Mentions can include fragments, examples or withdrawn instructions. Suggestions never choose a destination. Give the exact ordered paths from the original prompt, preserving spaces and folders. You can include a longer literal path even when only a shorter hint appears. Use new relative text names ending in txt, md, csv, json, tsv, py, js, xml or css. Never use a supplied source as a destination. The JSON list is limited to 3,000 characters. Separate unquoted names with a comma and a space. Put each complete source list on one line. Use straight quotes around multiword source names, especially when restricting access or requesting byte positions. Myrmia stops if it detects conflicting interpretations. Ambiguous wording can still be misread. Supply only the files intended for the task.

When confirming delivery, use short schedule sentences at the start or just after a sentence ending in an unquoted new output filename or dotted time. The reader recognizes a limited set of subjects such as doors, shop and meeting, and a few verbs with at or by, such as arrive, depart, open and close. For example, “Save hours.txt. Doors open at 8:35 a.m.” and “Arrive by 6 p.m.” work. “Return at 11 P.M.” can mean a file named “at 11 P.M.” to the reader and may stop intake. Use 24-hour times such as 23:00 if the meaning is ambiguous. A time expression never adds a new supported file extension.

An empty list selects a text answer stored internally as `response.txt`. Explicitly requesting `response.txt` selects a named output instead. Declining stops the submission.

Time continues while you decide, including across restart. An answer cannot increase the budget or authorize changes to the original project. The trace marks later calls as assisted. A correct destination alone says nothing about the quality of the contents.

## Give it a project folder

Choose a private state directory outside the project. The following request goes through the ordinary planner and returns a reviewed text answer or an explicit failure.

```python
from myrmia import Client

with Client() as client:
    try:
        print(client.ask(
            "Compare the published estimates with the analysis script. Which inputs disagree?",
            project="study",
        ))
    finally:
        latest = client.submissions()[0]
        record = client.trace(latest["id"])
        print(latest["id"], latest["status"], latest["run_id"])
```

Use `project` alone for a directory or `files` for a mapping of short names to text. Select only material the worker may read, including hidden files. A directory can contain up to 4,096 regular files totaling 64,000,000 bytes. Keep names distinct after case folding and Unicode normalization. Links and ambiguous paths are refused. Myrmia saves an input snapshot with relative paths, sizes, content hashes and exact bytes. Directory permissions, timestamps and empty directories are outside this snapshot.

**Requesting files.** For [several new text files](python.md#request-several-files), use `client.submit_prompt` or `myrmia ask --queue`. List each destination explicitly, for example “Write report.md and tables/totals.csv.” Keep any original files in a separate project folder. Check the recorded destinations and reopen the current results together.

A direct instruction such as “Save totals.csv. Write a short note for the team in handoff.md.” also names both files. Myrmia recognizes a limited set of output nouns and short recipient phrases. “Write about the figures in data.csv” describes an input. For a complex request, put the output in its own sentence, such as “Write lunch-plan.txt.” Myrmia can overlook the name in “Write a short recommendation for the event coordinator in lunch-plan.txt.” Check the returned filename before relying on the result. Choose one name per output and keep new destinations distinct from attached sources. A conflicting “in” destination stops intake before inference.

During an ordinary project call, a failed textual MYRMIA operation gets one chance to recover if time and calls remain. The next message explains how that worker can finish. Two consecutive failures stop that invocation. A successful operation resets the count. A failed optional plan may still leave room for the direct writer under the original limits. If a local server rejects required file tools, the worker stops. A failed checker cannot approve the files. Inspect the workspace errors and any discarded plan in the submission trace. Shared document calls have separate rules. A medium Ollama file check stops at the first failed read.

**Commands in replies.** A writer can ask a question, use a workspace command or return finished text. A reply that embeds a reserved `MYRMIA` object inside the finished text can stop the attempt. Open the board walkthrough and check **File delivery** for the exact call. The command stays in the recorded reply. Myrmia does not execute it or save the mixed reply as the answer. If the worker already wrote a file with a tool, Myrmia can still review that file.

For documentation, name `MYRMIA` in the original request and ask for a simple command example inside single backticks on one line or on its own line in a closed code block with three backticks or tildes. Use one complete question or workspace object per example. For example, ask “Write help.md explaining MYRMIA. Show the note command as inline code.” The file can then contain `` `MYRMIA {"note":"blue"}` `` with single backticks around the command. A bare command by itself still addresses the harness. Typed permission and revision commands remain reserved even inside examples. Describe those in words. File contents, notes and planner suggestions cannot enable the exception.

**Source views.** In a project folder, Myrmia can show the source of numbered Jupyter cells without running code. A worker can add `"cells":true` to a read or outline command to skip stored outputs. A source-cell read can satisfy an ordinary notebook lookup. It cannot satisfy requests for original byte positions, stored outputs or notebook metadata. An ordinary notebook read uses the original JSON. When a local installation of Poppler's `pdftotext` is available, Myrmia can also extract a page-labeled text layer. PDF reading offsets refer to that extraction. Scanned pages, plot shapes, colors and layout require separate evidence. Extraction can omit content or misorder columns. Check claims against the original. Downloads and requested file metadata refer to the unchanged original bytes.

With room to spare, a folder prompt can include up to 9,000 extra bytes of excerpts, prioritizing exact relative paths, then filenames, structured views and matching path words. The raw preview, supplemental excerpts and subsequent reads are separate. A short preview cannot establish that a whole source was read. PDF conversion uses fixed system locations on macOS or Linux, with a five-second timeout per file. The view builder allows up to ten seconds in total subject to the submission deadline, 8 MB per view and 16 MB of views per submission. Inputs over 32 MB for PDFs or 8 MB for notebooks skip conversion. Missing or failed conversion leaves the original available.

**What the worker can see.** A planner, writer or reviewer can share and retrieve tentative notes even without files or subtasks. Each continuation consumes a call. A folder assignment can spend up to 15 turns on lookups and notes together, subject to the remaining budget and required reads. If no continuation fits, a scratchpad command cannot serve as an answer. Myrmia preserves line endings from submitted UTF-8 inputs in direct prompts and document sections. For attached requests the planner gets a file index and text samples as space allows. A model can request further listings, search a text file, zoom into byte ranges, or leave tentative notes for other work on this submission. A page request uses another model call to continue. Myrmia checks for a halt or timeout before each workspace action, including individual writes in one reply. Pending work and review need room too. A worker may stop with unread files or fail to use the available operations. A binary without a readable text view, including a PDF whose conversion failed, remains available for download and is listed as unsupported for text reading. Requests that clearly require reading such a file, including a summary of every attachment, stop before inference. You can still ask about file metadata or restrict the request to readable sources. For questions about SHA-256, MIME or file metadata, Myrmia includes the saved digests and media types inferred from filenames. For a direct request to list filenames, paths, extensions or sizes, the writer and reviewer receive the requested index even when it exceeds the usual sample. A direct question about the recorded properties of a named file can be answered without retrieving omitted text. Asking for its contents as well still requires evidence. If the requested metadata cannot fit, narrow the question to fewer files. This interface produces an answer. It does not execute the uploaded project or apply patches to it. A board job can request a unified diff as a file. When a recognized change requires writing workspace files through a tool, Myrmia budgets a follow-up call after the write, plus the review. The required write has its own turn alongside the limit of 15 project lookups per assignment. All sends still count toward the submission limit. Asking this route for both a patch and separately modified source leaves an unmet requirement. Choose output names distinct from the inputs, including the default page name `index.html`.

The [text document reader](document-processing.md) still builds a tree of section and merge tasks for large `files` inputs. Directory reading is on demand. When discovery is required, rereading only bytes from the original sample cannot satisfy it. Notebook cells use separate offsets and a requested cell page counts independently of the JSON sample. For an explicitly named incomplete source, Myrmia checks for new bytes from a named file after fitting the page into the prompt. This includes names in accepted instructions and checks. A direct instruction like `Use only sub/a.txt.` restricts project samples and page reads to that path. A named exclusion such as `Do not read b.txt.` removes that file from the readable sources for planning, writing and review. For flat text attachments, `Use only a.txt.` limits the workspace, document processing and model evidence while preserving all originals in the trace. Start a new submission to change that selection. A shared document digest cannot isolate different child selections. Use a project folder for that case. The file index remains visible. Child assignments can narrow this selection in their goal or check. A worker sees a scratchpad note only when it can use all the sources available to the author. The parent retains access to its children’s notes. The full trace retains every note. Each explicitly scoped child whose sample omits text gets a separate read allowance. A read must reach that child to count. A child’s exclusions apply within the parent’s selection. Files outside the selection cannot consume a required read. Supplemental excerpts supplied to the writer are tracked by file, view and range. If a reviewer has less room for the same evidence, it must retrieve the missing ranges before its verdict counts. If its scope misses the source named by the parent, the parent still needs a read. Missing or conflicting explicit filename selections stop the request. Draft costs reflect the proposed instructions and checks. If the entire selected text fits, unrelated files do not require a lookup. If you clarify which incomplete file matters, a read from another file cannot pay for that lookup. After work begins, use a clarification reply or resume a stopped run to switch the selected files. This reopens the assignments with fresh workspaces and scratch notes. Previous notes remain in the trace. The budget must cover reading the selected file, repeating the affected assignments and finishing the answer. This check does not establish exhaustive coverage. A matching local llama.cpp server can report its active window through `/props`. Where capacity is unknown, the default estimate is 4,096. Inspect the recorded estimate before changing a context limit.

### Count project tokens locally

For a text answer from a project folder, you can opt in to measuring the actual local chat template. This can keep earlier evidence in a small context when a byte estimate would drop it. Use an explicitly selected, unpriced llama-server worker at `http://127.0.0.1:PORT/v1` without credentials or reasoning controls. Pass the worker ID you registered as `worker_id`.

```python
answer = client.ask(
    "Compare the dates in the meeting notes. Which dates changed?",
    worker=worker_id,
    sole_model=True,
    project="study",
    project_tokenizer="llama.cpp",
)
```

The option also works with `client.submit_prompt` and `myrmia.ask`. It is independent of the paged document reader. Use a plain project folder without paged reading, a router or cloud access. Existing requests keep byte estimation. The initial file previews and individual page limits still use bytes. The worker measures outgoing messages using the local server's properties, chat template and tokenizer. It leaves room for one leading token, 256 safety tokens and up to 512 requested reply tokens before removing older whole exchanges. It then makes any extra room available to the reply up to its role limit. A latest result that cannot fit stops the turn.

The `project_size` field on each send reports the rendered input tokens, window, margin and leading allowance. Invalid metadata, an unexpected model, incompatible usage counts and a smaller window can stop the attempt. A sent call still counts even when its reply is rejected. Repeated metadata requests take time. More retained history also means more input for the model. The setting cannot recover a source the model never read.

## Restrict inference to one worker

For an explicit single-model condition, pass `worker=worker_id, sole_model=True` or choose **Only this model** on the board before drafting. This bypasses OpenJev and requires the selected endpoint, worker and model to stay fixed. Each returned model ID must match. A missing or different ID stops the request. This checks provider-reported identity, not server internals. An ordinary worker selection alone still allows eligible planning advice.

## Follow an attempt

Use [Runs on the board](board.md#draft-a-run), `myrmia trace` or [the Client](python.md#job-fields). A submission exists before a Run. An invalid request, model startup failure or unfinished draft may have only the submission ID. A linked submission points to its Run. Check the Run status for the final outcome.

After a redraft, the board shows the original goal first. The downloaded trace lists each version in `requests` in order. Match an event’s `submission` to the corresponding request ID to see which wording was active. The top-level `request` is the selected version. Events follow their saved sequence across versions.

For the final linked chat answer, the writer gets one instruction about when to stop and ask. Use the supplied rules and files first. Where the format allows, give labeled alternatives or flag uncertainty in a requested draft. Ask when the user requests consultation or a missing choice prevents a compliant answer. For example, conflicting dates need not prevent drafting an invitation with a clearly marked date placeholder. Selecting one final date may still need the user. This is guidance to the model. A question command still pauses the run, even if the answer was already in the request.

When a worker asks a question, Myrmia checks whether the remaining calls cover every reopened branch and its checks. If they do not fit, the question stays open. You can deny the request or explicitly extend the allowance before answering. After an interruption with a saved writer reply and a reserved, unsent review, Myrmia can use that reply for review without repeating the writer call. It can repeat a local exact comparison or apply a saved rubric verdict to its candidate. An interrupted shell check or incomplete browser interaction can leave the job unresolved.

To check what reached the user, run `myrmia --state-dir state results RUN_ID` (using your state directory) or call `run.result_manifest()`. An intake error with a submission ID can be inspected with `myrmia results SUBMISSION_ID` even before a Run exists. Only a completed root publication counts as a delivery. Use `myrmia results RUN_ID --candidates` to inspect saved drafts. See [how to interpret the inventory](python.md#check-what-a-run-delivered).

The local trace contains the original request, archived input metadata, planning decisions and application messages, tool calls, replies, available model identities and usage, and failures. A saved check marked **NO VERDICT** means a review could not reach a decision. **FAIL** means the output was rejected. Both leave the candidate unpublished. Compare the selected model with the returned ID. A missing or different ID leaves attribution unresolved. An application request records the payload prepared for transport. If guidance changes while a worker is queued, Myrmia can discard the stale prompt before dispatch and use the remaining budget to rebuild it. A following `not_sent` event means transport never began and the call was released. A network error after transport begins leaves delivery uncertain and the call counted. Provider internals and server-side formatting are unknown. Screenshots and transport authentication headers are excluded. Treat the entire state directory and any copied trace as private. Model-visible content can include confidential data.

**A real example.** On six QASPER training papers, each of two Myrmia configurations reached a writer every time. Neither delivered a final answer. Eight of eleven reviewers gave no verdict and three rejected the draft. One writer sent a command mixed with an answer. When inspecting a long request, follow the final writer through review to the caller outcome. A complete set of intermediate summaries can still end in an error.

**When the checker misquotes an answer.** On the first review of an ordinary local text answer, Myrmia can ask the same worker to check the unchanged answer again. This applies when a plain approval contains a nonliteral quote. It requires a spare call, enough time and enough room for the original evidence, instructions and full reply allowance. It never edits the quote. A rejection still goes through the usual repair checks.

Look for `review_decision` in the submission trace. If a second review is sent, its `review_of` field identifies the first call. Both calls use the same verification attempt and count separately against the budget. The second approval must quote the answer body exactly. The check excludes common Markdown headings and table headers. Plain labels can still be ambiguous. A literal quote alone cannot establish factual accuracy. The retry is limited to one turn. Specialized review protocols, prior failed reviews, projects, paged reading, browser checks and remote services do not use this path.

## Request an interactive result

[Install the browser extra](checks.md#check-an-interactive-page). Give the reviewer a short sequence of actions with a result you can verify by hand. For example, doubling a recipe should double the ingredient quantities. Returning to the original serving count should restore every quantity.

```python
from pathlib import Path
from myrmia import ask

page = ask(
    "Build a single HTML page for scaling pancake batter. Start with 2 servings, "
    "150 g flour and 200 ml milk. Include Double and Reset buttons. "
    "Use inline CSS and JavaScript. Fit phone screens.",
    check=(
        "Click Double. Confirm 4 servings, 300 g flour and 400 ml milk. "
        "Click Double again. Confirm 8 servings, 600 g flour and 800 ml milk. "
        "Click Reset and confirm the original quantities for 2 servings."
    ),
)
with Path("pancakes.html").open("x", encoding="utf-8") as file:
    file.write(page)
```

Inspect the generated code before opening `pancakes.html`. Try the same sequence yourself and check the layout on a phone. The file is created only if it doesn't already exist. If review stops, the next section explains how to find the saved run.

Asking for a **single HTML page** or **single HTML file** selects the browser path. You can also set `format="html"` explicitly. Set `format="text"` to request source code as plain text without launching Chromium.

### How a page gets built

With the default budget and no attachments, Myrmia looks for calculations it can assign separately. One author may handle the recipe. A music app might need separate workers for sound generation and WAV export.

Each worker uses the selected model in a separate conversation. The planner defines what each function takes and returns. A reviewer checks the code. Myrmia then combines the functions with the page and tests it in Chromium. A failed test can trigger [targeted repairs](checks.md#keep-working-behavior-during-repairs).

With fewer than 12 calls or with attachments, Myrmia requests design and behavior notes if the budget allows. Otherwise one author builds the page. `plan=False` skips the split and keeps browser testing.

### Use a dataset in the page

Pass `page_data` when the browser needs a complete dataset and the model only needs its shape. Myrmia archives the serialized JSON as `page-data.json` for `client.original`, including when the call budget is too small to start. This dataset stays out of text samples and file tools. Describe field order, units and any known answers in the prompt. For example, pass `page_data={"measurements": [[0, 15], [1, 18]]}` and ask for an interactive plot of `window.measurements` with rows of day number and temperature in Celsius. See the [earthquake example](gallery.md#try-automatic-planning) for a full experiment.

Use up to 16 JavaScript identifiers and 8 MB of serialized JSON. Avoid browser globals and names starting with `_` or `on`. Use this option without `files`. The client records the data in local state and embeds it in every HTML version. Planning, generation and repair prompts receive the variable names. **Review can expose values** to the selected worker through page text, browser observations and download previews. Share a page only if you can share all of its inputs.

## Read the call balance

After a submission, inspect `client.trace(submission_id)["balance"]`. This includes earlier linked drafts. `dispatched` counts each admitted call once, including uncertain sends. `held` counts reserved calls awaiting dispatch. Add these to `uncommitted` to recover the active call ceiling. An unlimited ceiling and its uncommitted balance are both `None`. A continuation can change the ceiling. The first limit remains in `initial_ceiling`.

For example, planning once and then writing and reviewing once under a four-call ceiling leaves one call. A repair followed by another review needs two. A held review already counts against the limit. Avoid adding the Run's raw `calls_reserved` to `calls_made`, since the first includes the second.

Open each `send` in the trace to see the reservation, role, source version, messages, effective timeout and balance at dispatch. Before Run creation this balance covers planning and the protected minimum. After creation it covers the Run's remaining allocation, with earlier drafting deducted. `required` counts mandatory work still needing funding. `optional` shows remaining call room beyond that work. The authority to spend still depends on the current inputs, deadline, capacity and other limits. A detailed trace may contain private source material.

Compare `recorded`, `without_reply`, `cancelled` and `discrepancies` with the transport history. A stopped or interrupted job can lack a complete capture. Keep uncertain costs outstanding. For token totals and bill estimates use `client.usage`. The Run ledger tracks registered prices. It cannot certify a provider's invoice or enforce a rate the provider has not bounded.

### Experimental planning choice

The default keeps the existing planning policy. In a local experiment, set `preserve_recheck=True` on `Client.ask` or `Client.submit_prompt` to let Myrmia skip an optional planning call when that call alone would consume room for a possible repair and recheck. This covers ordinary fully supplied text with a measured context and a supported reviewed direct route. Explicit project work, required reading, browser checks and earlier planning bypasses keep their existing behavior. `plan=False` still disables planning.

Look for `draft_choice` if a request reached that decision. Compare `proposed_skip` with `skip`. The screen allows for repeated sources, prompt formatting and generation. Myrmia checks the rendered input again before sending it. An unknown repair duration means two calls might fit the count and still exceed the available time. No repair is forced and a missing verdict still stops publication. The workflow screen uses English cues and may miss requirements. Leave this experimental setting off for normal work. The development trial did not meet the threshold for advancing it.

### Keep paragraph IDs with excerpts

If an attachment labels its paragraphs, a short excerpt taken from the middle of a paragraph may lose its ID. Try `paragraph_labels=True` in `ask` or `Client.ask` to supply a separate list such as `paper.txt:185 → [E78]`. This says the original line starts with that label. The line number and the paragraph number can differ.

Use `files`, `sole_model=True`, the default automatic format and a local unpriced `qwen4:35b-a3b-dflash2-nvfp4` worker at `http://127.0.0.1:11434/v1` with automatic reasoning. The experiment applies to the final text writer, its repairs and its reviewer on the hierarchical document route. It is off by default. Projects, the shared pool, paid or credentialed workers, paged documents, structured record excerpts and exact-command requests bypass the experiment.

Myrmia considers selected original `.txt` and `.md` attachments with simple filenames. It skips collections with more than 128 files and scans up to 1 MiB per eligible attempt. It looks for unique bracketed labels of 2–24 characters that begin with a letter and contain a digit. It skips ambiguous matches, including a line number shared by excerpts from different lines. Missing labels do not establish that a paragraph is absent.

On each eligible send, the list gets at most 512 extra bytes. Myrmia keeps the original excerpts and reply allowance. Check `paragraph_labels` on the submission's `send` event for inclusion, UTF-8 bytes and the character interval in the first user message, or a reason for omission. Ineligible routes can omit the field. Only the original excerpts count for quote checks. Offline replays verify message contents. The effect on answer quality is unknown.

### Leave room for a repair when reading large attachments

With `protect_tree_recheck=True`, a local text request can limit optional planning calls. For example, if six sections, three merges, a writer and a checker require eleven of sixteen calls, the planner gets up to three. It can read attachments and share notes before its final turn. Myrmia declines tool requests on the last planning turn and optional splits that would use the remaining two calls. The original attachments and question still go through the normal document process. The setting is off by default and is separate from `preserve_recheck`.

Try this only on ordinary text attachments with a measured document hierarchy, a finite deadline and call limit, and a single local unpriced OpenAI-compatible service slot. Project, router, paged, HTML and earlier planning bypasses keep their existing behavior. The output classifier must recognize a reviewed text request. A longer description can be classified as unresolved even when it asks for a table. In that case the limit stays inactive. The English workflow check can also miss explicit requirements. If a plan needs more inspection, leave the experiment off.

In an offline replay of twelve paper requests, the planner limit freed two calls on four histories. Each affected planner saw between 181 and 2,048 fewer unique bytes. One lost two relevant method names from its messages. All papers stayed attached. A question about the number of nodes in a computer cluster triggered the workflow exclusion. The replay stopped before execution, so the effect on live answers remains unknown.

Inspect `tree_planning` for eligibility, the preview minimum and draft limit. When the setting applies, `tree_handoff` records actual remaining and required calls. A changed document tree may leave fewer than two spare. The margin applies only during planning. Readers can use it, and it does not guarantee enough time for a second answer and review. An incorrect approval may leave both calls unused.


### Why a reader can stop with calls left

The uncommitted total includes work that later tasks still need. In the ordinary document tree, a section reader or merge can receive at most one optional follow-up. If no follow-up was allocated, other tasks can already need the available calls. If a reader used its local allowance, look for its earlier operation and follow-up. Even correcting a malformed request can use that turn. With pooling enabled, “The shared pool has no optional call for this document reader” means no optional call was available to that reader at that point. The pool can also refuse a repeated failure or a correction with only one optional call left. A note request alone does not establish that the note was shared.

For these stops, inspect `PromptError.task_id`, `category` and `hint`. Older records use “No spare project calls” for several cases. Compare the recorded requests and balance before deciding whether to increase the limit.

### Share optional calls across agents

Pass `shared_pool=True` to Python `Client.ask` or `Client.submit_prompt` to try on-demand allocation. It is off by default. On linked OpenAI-compatible prompts it includes the planning protection above when eligible. Even when planning is skipped or the output type is uncertain, readers, merges, writers, child tasks and reviewers can draw from the same run for permitted workspace or document lookups. This does not change file access or enable new tools. Other entry points and adapters keep their usual rules.

For example, if eleven calls remain and eight are required, a reader can use two of the three spare calls. That leaves only one spare, too few for a repair and a fresh review. The harness warns about this tradeoff and asks the model to finish on the last call. The displayed balance can change while waiting. The actual send must fit the current call and cost limits, clock and context. It cannot take a call committed to another task. The usual tool loop limit applies even with unlimited calls.

For new pooled requests, the first estimate says how many spare calls may remain **after turn 1 of this exchange**. The planner counts its own call and sets aside any planning reserve. Execution already holds the first call. Subsequent workspace prompts can show an updated estimate after the current turn. The initial estimate stays in the earlier message. Follow the most recent instruction, especially **Final call**. Counts are advisory and may be omitted to keep room for evidence and the answer. With exact project token counting or a paged budget, Myrmia checks the first hint against the rendered request and skips extra counts on follow-ups.

The dispatch record subtracts required work from uncommitted calls. An agent can have fewer usable calls because of a planning reserve or cost limit. To see what actually happened, compare the messages in **Inputs** with the call balance and the next workspace result. Older recordings keep their original wording.

Repeated results, unsuccessful searches and malformed requests can receive one correction per attempt if at least two spare calls remain. A further miss stops that attempt. The model can still ignore a finish instruction. A shared note becomes visible only after the follow-up returns normally with current inputs and no model identity conflict. Sole-model runs also require a reported match.

In a trace, `pool` events show the available estimate and decisions. A proposal can still be refused. Follow `pool_parent` on a `send` back to the call requesting it and check the transport receipts for actual spending. Read `workspace` for the operation and the next payload for the page the model actually saw.

### How agents reply and how failures are reported

New pooled chat prompts record `communication_version=8` in the request options. Older queued requests retain their original instructions. On unrestricted text passages with enough room, Myrmia can point out up to eight codes present in both the passage and the planner’s accepted instructions. Readers still need to verify the fields.

For unrestricted CSV and TSV attachments, the harness can also follow an identifier across tables. For example, a user asks about order AB-42. Its row includes a part code. A reader covering stock can get that code and a copy of its stock row, even if it starts before the order reader. The harness looks up exact fields. The model must judge whether these records go together and apply any corrections. A shared code alone can be ambiguous.

This lookup starts with simple codes such as AB-42 from the question, or from the accepted planning instructions if the question names none. It follows one link. It skips restricted selections, projects, split assignments, guided revisions and paged requests. It uses at most 32 input files, 512 KiB of table data, and single-line records. The optional hint can include a header and up to eight complete rows from the current passage. It yields to the evidence and reply allowance. In the trace, `record_candidates` shows possible matches. Check each send’s `record_hint` for the variant used and its source locations. File indices start at zero, row numbers at one including the header. Each linked ID records one example with the source file index, row number and matching code. This costs input tokens and cannot replace a required read.

When a planner uses an exact ID search, Myrmia can also give the writer and checker the original rows behind the planner’s claims. This is limited to complete rows starting with a unique matching first field in the same table. The search must have reached the planner, and each row must connect to the task IDs or an earlier matched row. The same source restrictions apply. Myrmia omits the block if it cannot fit with reply and review space. The trace records the fitted search in `planner_row` and lists the file index, row number and originating call in each recipient’s `planner_evidence`. A planning suggestion alone is never proof.

Starting with version 6, Myrmia can also preserve targets when a proposed split costs too many calls or planning is skipped. For example, the question may name a manifest containing one batch ID per line. Myrmia looks for up to eight IDs from the question or one explicitly named text or Markdown file up to 8 KiB. It looks for unique first-column records and follows one exact column name to another table's first column. It can show the matching rows to each reader, the writer and the checker. The writer and checker can get up to twelve records within 3 KiB including any existing planner evidence. Unknown or conflicting keys can prevent this lookup. The original sources and any exceptions still determine the answer.

A room ID like `MAR-205` can look like a date. Starting with version 7, Myrmia can follow such a link when the two tables share the exact identifier column, such as `room_id`, and only one row matches. This exception covers three uppercase month letters, a hyphen and three digits. It skips questions that combine direct targets with a named list. It does not turn dates in questions into targets. A match comes from the archived table. The checker can still miss a separate passage the writer retrieved later.

Version 8 can also use the same ID in each of two named tables. For example, ask “For each item in list.txt, compare stock.csv and demand.tsv.” Use one to six ordinary IDs on separate lines with no heading. Both tables must start with the same specific field, such as `item_id`, and have unique keys and no other shared columns. Each reader can see its own matches. The writer and checker can see both sets of original rows. These are tentative hints. Myrmia makes no decision from the ID alone.

This shortcut is limited to the three named files, an unrestricted request about the listed items, and no separate selection criteria. The noun needs to match the ID field, such as “item” or “items” for `item_id`. It recognizes simple wording such as “for the items in list.txt” and “which items on the shopping list (list.txt)”. Start with the request itself. Later sentences can specify calculations, decisions and formatting. Myrmia checks common wording, so unfamiliar phrasing, exclusions or a separate detailed check can prevent the shortcut. Always check the resulting selection against your request. The normal document workflow still runs.

Look for `source_candidates` in the trace and compare it with `source_evidence` on actual sends. A candidate can be omitted when space is tight. Reader sends record the origin under `record_hint.source`. A declined draft cannot supply target IDs through this mechanism. Planning limits, verification and the shared pool setting are unchanged.

If an internal reader or merge returns only a Markdown heading naming `MYRMIA` or `LOOKUP` followed by a single matching command object, Myrmia keeps the reply in the trace. It neither runs the command nor saves it as a summary. Check the receipt for `summary_command` and advance to see whether the same node got a correction. The ordinary route needs a remaining offer. The shared pool needs at least two spare calls for this correction and checks capacity again before sending. A repeated command can stop the task. A correction still counts toward the original limit.

A wrong search prefix or an unsupported action field can trigger a specific syntax reminder without executing a command. Myrmia gives each model its assignment and, where space permits, a final reminder about the expected reply. Readers should return the summary directly and limit absence claims to their passage. Merges combine positive matches and updates across passages. An optional file or scratchpad request must be a single prefixed operation on its own turn. The harness distinguishes malformed replies from unsuccessful or repeated searches and can spend one funded correction. A bare command-shaped summary never publishes a note. Document checkers still have to quote actual answer text exactly, including Markdown. A bad quotation can prevent delivery even when the candidate looks right.

`Client.ask` raises `PromptError` when the run stops without an accepted answer. The exception retains its original message, `run_id` and `status`. Read `category`, `hint` and `task_id` for more context. The categories are `protocol`, `retrieval`, `resource`, `provider`, `verification` and `unknown`. The task ID may be absent if the stop is run-wide or ambiguous. Check the run and exact receipts before deciding whether to continue.

```python
from myrmia import PromptError

try:
    answer = client.ask(question, files=files, worker=worker, shared_pool=True)
except PromptError as error:
    print(error.category, error.task_id, error.hint)
    trace = client.run(error.run_id).submission_trace()
    raise
```

## How the budget works

### Local Ollama file reviews

An experimental setting is available for `qwen4:35b-a3b-dflash2-nvfp4` on local Ollama at `http://127.0.0.1:11434/v1`. Use a zero-cost worker without credentials. Select the setting before submitting the project and leave it unchanged until the run ends.

```python
worker = client.add_worker(
    "qwen4:35b-a3b-dflash2-nvfp4",
    endpoint="http://127.0.0.1:11434/v1",
    reasoning="medium",
)
run = client.submit_prompt(
    "Write inventory.csv and summary.md from the attached stock list.",
    project="stock",
    worker=worker,
    sole_model=True,
)
run.wait(only=True)
print(run.result_manifest())
print(client.usage(run.id))
```

On this worker, `auto` and `none` leave reasoning off. Switch back with `client.configure_worker(worker, reasoning="auto")`. Medium applies only when verifying the [grouped file output](python.md#request-several-files), including a single nested path. The planner, writers, child checks and ordinary answers keep their usual settings. Requesting the sole model also bypasses the optional planner classifier.

For each grouped check and follow-up read, Myrmia keeps the ordinary response target and requests a combined ceiling of 4,096 tokens with medium effort. Ollama decides how much to spend on reasoning. The assignment keeps its original clock and call allowance. An unconfirmed or insufficient active context stops the check before that send. During a medium check the reviewer can read the project and scratch notes. It cannot post notes or change files. A missing reasoning signal, incomplete reply or unresolved read can leave correct candidates unpublished.

In `run.submission_trace()`, look for `review_window` and `generation` on the send and `separate_reasoning` on the receipt. Generated usage includes reasoning once. A missing separate count stays unknown. Compare `medium:verify` with `plain:verify` only within the same worker configuration. A timing estimate needs multiple observations. The setting can take longer and cannot establish correctness on its own.

#### Include a single named file

For the same local worker, `medium-files` keeps grouped reviews at medium and adds a medium check for a new top-level `.txt` or `.md` file. The setting persists on the worker. Use `submit_prompt` with automatic formatting. Supply any project folder through `project=` or put the facts in the request. This example assumes the worker and Client above.

```python
client.configure_worker(worker, reasoning="medium-files")
run = client.submit_prompt(
    "Write hours.txt with the flower stall hours from 10 to noon.",
    worker=worker,
    sole_model=True,
)
run.wait(only=True)
print(run.result_manifest())
for event in run.submission_trace()["events"]:
    if event["kind"] in {"single_review", "send", "receive", "context_stop"}:
        print(event["kind"], event["data"])
client.configure_worker(worker, reasoning="auto")
```

Keep traces private. They include the request and can contain file contents. On the board, open **Runs → Inspect submissions and drafts → Walk through this submission**. Look for `ollama-single-review-v1` and the timing class `single:verify`. In a split the final root check uses this policy. Children keep the ordinary setting. Reviewers may read notes and project files. Each follow-up keeps previous reads and needs room for all messages plus the combined allowance. A check stops if that context cannot fit. Even a one-line file needs a literal quote after PASS. Myrmia binds the review to the saved candidate and publishes the checked bytes. A missing decision or changed candidate can leave you with no delivered file.

The extra setting excludes ordinary text answers, edits, document inputs through `files=`, shared-pool runs, the project tokenizer and alternate single-file prompts. Caller confirmation is incompatible with these medium workers. Use `medium` to keep only grouped reviews at medium, or `auto` to disable both. The original first-review experiment used fixed drafts, allowed the same 4,096 tokens at both effort levels and executed no tools. It found no net gain in correct approvals on requests with attachments. It does not establish that this setting improves delivery.

A [follow-up comparison](https://github.com/ContextLab/myrmia/blob/task-object-verification/plans/allocation/body-review/results.md) tested a JSON file description and revised instructions at the usual limits. At medium effort the reviewer approved two more correct drafts and supplied one fewer usable correction. Only the reviews were live. The experimental instructions remain outside the product.

In [twelve paired submissions](https://github.com/ContextLab/myrmia/blob/task-object-verification/plans/allocation/reopened/results.md), four medium-files requests and three auto requests delivered a file that passed all checks after reopening. Medium review caught a repeated pattern and Myrmia repaired it. One medium delivery lost credit for an unsupported claim. Reviewers sometimes quoted the filename heading Myrmia added to the prompt, leaving correct files unpublished. Keep this setting optional.

A [second delivery comparison](https://github.com/ContextLab/myrmia/blob/task-object-verification/plans/allocation/line-review/results.md) kept medium review in both settings. Showing the file as a list of JSON strings yielded 3/12 successful deliveries versus 6/12 for the original review prompt. On two one-line files Qwen echoed the JSON without giving a verdict. The experimental format is disabled.

### Loopback GGUF controls

For a loopback Qwen4 GGUF server, set `reasoning` on `Client.add_worker` or `Client.configure_worker`. This applies to new submissions. Keep the setting fixed through review. A change can invalidate an active request. Other models keep their existing behavior.

| Setting | Requested thinking tokens per call |
| --- | ---: |
| `auto` (default) | 1,024 for verification, off for other roles |
| `none` | 0 |
| `low` | 256 |
| `medium` | 1,024 |
| `high` | 2,048 |
| Integer, for example `8192` | Requested limit for this worker, with zero turning thinking off |

For a model that needs longer reasoning, use `client.configure_worker(worker, reasoning=8192)`. The setting belongs to the registered model and endpoint. You can set a different value on each worker. The presets are starting points. Myrmia does not infer a model’s ideal allowance from its name. Numeric settings request the token cap directly, without sending an effort label. The send event records both the requested and fitted amounts.

The same response target applies at every level. Myrmia reserves the response first, adds as much thinking as fits and allows eight tokens for delimiters when thinking is enabled. The server enforces a combined generation limit. This cannot guarantee an exact visible length. Servers may ignore the requested thinking limit. Check the send event for the fitted targets and the receive event for the stop reason. A partial verdict cannot publish an answer. Higher settings can take longer and still hit a deadline.

```python
client.configure_worker(worker, reasoning="high")
# After submitting and running a request
report = client.usage(submission_id)
```

The report joins every recorded send in the submission and its prior drafts, including tool follow-ups, checks and repairs. Service time sums recorded intervals, which can overlap. Generated tokens include reasoning. When the provider supplies the split, other generated tokens can include tool calls. Missing counts remain unknown. With `retokenize=True`, the client sends public text replies without tool calls to the same local Qwen4 server if the model ID matches. The difference between generated tokens and retokenized text includes formatting and stop markers. It is only an estimate of non-visible work. No private reasoning text is needed.

For remote token costs, use `custom` for a CLI endpoint without a named provider. Pass a rate card keyed by provider and exact model, for example `rates={("openai", model): {"input": input_rate, "cached": cached_rate, "output": output_rate}}`. Supply USD per million tokens. Optional `cached` and `cache_write` override the input rate. Optional `reasoning` overrides the output rate for that subset. Omit an override only if the base rate applies. Missing rates, unconfirmed model IDs or missing required counts make the total unknown. Inspect `unpriced_calls` and `priced_subtotal_usd`. This retrospective estimate excludes other fees, discounts and outside activity. It does not change billing authorization or spending limits.

For a serial document tree under a deadline, Myrmia can skip a discretionary draft when only one call remains beyond the mandatory work. Without comparable timings, the scheduler uses estimated passage and merge input sizes to divide the available time, keeping time for the writer, reviewer and save. A failed required passage blocks further unsent document work. A recorded send does not guarantee the server finished processing its input.

For a timed document job, look at the `allocation` events before and during run creation. With comparable observations for every required operation, Myrmia schedules independent sections on available slots. Merges wait for their inputs. Assigned writers wait for the shared digest. The estimate includes required reviews and saving. A missing dependency map or extra discovery work falls back to a serial reader chain. The bounded search can miss an arrangement. A forecast miss describes an estimate, and a search failure leaves feasibility unresolved.

When service times are missing, the trace says `timing="unknown"`. Myrmia still protects known work serially. The `pace` field in the allocation option and subsequent `allowance` events groups required sends by service class. `extra_per_unknown_serial_s` divides the time left after the first slot opens, saving, measured work and timeout reserves by the number of unmeasured sends. For example, 15 unknown calls and 599 seconds after saving give 39.9 seconds each on average. The actual share depends on input size. Reusing one interrupted observation as a reserve for each similar reader is a scheduling assumption. There is no required pace without a deadline.

An execution request has a separate ceiling of 600 seconds with a deadline or 300 without one. An attached draft has 300 seconds. A document job can stop if a supported conservative estimate reaches that ceiling. The adapter accounts for previous tool rounds, queuing and admission before sending and protects known continuations such as the acknowledgment after a write. A `forecast_stop` records a shortfall before charging another turn. The comparison against an individual share tolerates 50 milliseconds of bookkeeping. The request deadline and transport cutoff stay fixed.

The `busy` calendar represents earlier scheduled work. An empty calendar does not guarantee the server has finished a timed-out request. For document jobs, `prior_planning_timeout` flags a previous planning timeout at admission. A failed slot acquisition records `queue_stop` with the wait limit, elapsed wait and reason before a send. A count of busy observations is available for some local occupancy failures. It cannot establish continuous activity. No model call is charged for a failed acquisition.

To diagnose timeouts, compare the `allowance`, `send` and `service` events. The allowance is a ceiling. The send records queue wait and remaining time. Service measures the transport interval. The booked operation and the observed service class can differ. Requesting a page can take much less time than writing an answer about it.

Myrmia separates tool requests, file writes and acknowledgements from answers. If at least half the reported input was cached, it keeps answer, lookup, write and acknowledgement timings out of the cold estimates. Missing cache information leaves cache reuse unknown. A profile needs three completed observations in a comparable class. The conservative estimate uses 1.25 times the longest observation, including timeouts. Older profiles that mixed tool calls with answers are excluded.

For a serial document read without a supported estimate, Myrmia increases the current reader’s relative weight by 25% before dividing the remaining time. This is a provisional allowance. It keeps the save reserve and measured downstream estimates intact. A timed-out passage supplies an observed lower bound for subsequent work in the same stage and size class, even before there are three completions. The same rule applies separately to a mandatory lookup, a required file write and its acknowledgement. Neither inherits a plain answer’s estimate. A startup error cannot establish such a bound. These heuristics cannot tell whether a passage will fit a deadline on a new machine.

For a measured section with at least a quarter-second estimate, Myrmia can give the active reader a little more time when later work still lacks timing data. It needs a single acquired slot with no known competing work. The extra time is capped at 50% of the estimate and 1% of time left after reserving measured work, timeout bounds and saving, whichever is smaller. The other unmeasured operations share the remaining time. See `section_extra_s` on affected `allowance` events. This is a per-call limit. For example, with a 7.713-second estimate and 551.423 seconds to share, the reader can use up to 3.856 extra seconds. With only 20 seconds to share, it gets at most 0.2 extra seconds. A slow response can raise later estimates. Queueing, tool calls and admission still use the same request clock, and no extra model calls are granted.

**Forecasts for local text calls.** The send event's `phase_forecast` predicts prompt processing and generation separately. These observations do not set deadlines. Check `count` before interpreting a forecast. With fewer than three comparable cold replies, the estimate is absent. Compare the reported `generation_room_s` and `shortfall_s` with `timeout_s`, the actual send limit. A zero shortfall cannot guarantee completion.

Where a loopback chat server reports compatible timings and token counts, the receive event's `phases` contains fresh input and generated tokens, prompt and generation seconds, and remaining transport overhead. Missing or inconsistent values stay unknown. The estimator uses generated totals, which can include thinking. This does not measure private reasoning separately. Cached and tool responses are excluded from cold answer training. A timeout supplies a lower bound on service only. It cannot reveal which phase consumed the time.

The profile uses up to 96 recent observations per configuration in the state directory, including recorded timeouts. It separates registered workers, model and endpoint, system environment, slot count, workload, context, role, fitted limits and request byte band. A server can change weights or settings behind an unchanged model name. Changing background load can also affect speed. Use a fresh state for an independent measurement. The forecast multiplies the current request size by median prompt seconds per byte. It divides median generated length, capped at the current combined limit, by median generation speed and adds median residual overhead. The slower scenario combines observed extremes with a 25% margin. Neither is a confidence bound.

**Input time on the first send.** Under `phase_forecast.input_processing`, `first_send` marks the first recorded send in this submission. The server may already be warm. `minimum_bytes_per_s` uses the estimated framed request size divided by the timeout. Meeting that rate leaves no time for output or overhead.

First sends and later sends have separate histories of up to 96 comparable uncached inputs. A valid response cut short by the output limit can supply input timing even if all generated tokens went into separate reasoning. Look for `phases.input_eligible`. With at least three samples, compare `median_s` and `slow_s` with the timeout. The slow estimate uses the largest observed seconds per byte plus 25%. Check `bytes_range` and `seconds_per_byte_range` for the observed spread. These estimates do not change routing, call limits or answer checks.

**After a local planner timeout.** On a timed single-slot Client submission the first document reader can wait separately for the previous inference to clear. This requires a fresh run, the same worker and profile and no earlier competing work. The wait protects saving, measured costs and timeout reserves. Myrmia checks the slot before reusing an interrupted lease and recalculates the service window on acquisition. A busy server can consume more of the deadline. A shorter wait can also give up a feasible slot.

In the submission trace, inspect `recovery_acquired` or `queue_stop`. The `recovery` fields show the old queue allowance (`previous_s`, absent as a number if infeasible), proposed `recovery_s`, pricing time and effective `wait_limit_s`. Compare `waited_s` with that limit. Busy observations count polls. Idle confirmation means the server reported idle during a check. A queue stop uses no reader call.

Under `phase_forecast.length`, `fit_tokens` is the largest whole reply, including any reasoning, that fits the send timeout at the slowest observed generation rate and highest prompt cost per byte and overhead, with the same 25% margin on the sum. It cannot exceed the fitted combined token limit. If even the prompt and overhead exceed the allowance, `base_exceeds` is true and the count is zero. `past_over` counts longer replies in the comparable history. `cap_s` projects service time at the full combined limit.

With at least four samples, `tail_tokens` takes the length at rank ⌈0.8 × (count + 1)⌉ in ascending order, starting at one and capped at the combined limit. For four through eight samples this is the longest reply. `tail_s` uses that length with the same slow assumptions. `tail_exceeds` and `cap_exceeds` flag scenarios longer than the current allowance. A short reply can still finish easily after a warning. Completed replies omit timeouts and can miss shifts in workload. The rank does not promise 80% coverage.

For earlier jobs on the same endpoint in one state directory, Myrmia schedules their remaining work first when it has comparable timings. When earlier work occupies the service, Myrmia skips optional drafting that would run ahead of it. An isolated `ask`, `wait(only=True)` or synchronous draft can stop before taking an earlier timed reservation, even on a different endpoint or when service speed is unknown. With partial timings, both initial admission and dispatch budget known operations serially. Use `submit_prompt` and ordinary `wait()` to advance the queue in order. A writer and its synchronous review occupy the same slot in both the initial estimate and subsequent queue forecasts. Myrmia checks the estimate again when adding a job to the queue. Before starting a later job it also checks whether the writer and review can finish before an earlier job needs the slot for parallel work. The trace records those intervals and the number of jobs without usable estimates. Even without timings for a new job, an earlier reservation that fills its deadline can rule it out. Forecasts cannot guarantee service time or account for unrelated activity. Separate state directories coordinate active local sends. A final local writer reply keeps its lane for the immediate synchronous check. Each send still has its own charge, timeout and occupancy record. Future queue forecasts stay within one state directory.

Automatic text planning asks for methods, evidence and open decisions. Inspect the plan and any selected child assignments in the submission trace. On ordinary linked final text jobs, Myrmia omits the planner’s optional instructions and proposed acceptance criteria from writing, repair and review. The original request still governs the work. This does not remove shared notes, child results or user-authored guidance. See [whole-response word limits](checks.md#whole-response-word-limits) for an example of an independent delivery check.

Child writers and reviewers receive the original brief, accepted instructions and natural-language acceptance criteria as context for their own assignments. The exact-file checker keeps the expected contents out of that context.

The clock starts at intake. A planning call, tool follow-up, repair or HTTP fallback consumes one call each. A reviewed answer needs at least two calls. Each reviewed child adds two, each document section or merge adds one, and an exact text check uses no reviewer call. A browser test needs both an action plan and an evaluation. The page planner can use spare calls for notes. If those run out, the ordinary prompt route keeps the writer and both browser calls funded. A planned HTML job holds 12 calls for planning, up to three functions, integration, browser work and a possible repair pair. A larger plan can still fail on time, context or an unavailable tool.

Myrmia can send a short, self-contained question with small text attachments straight to a writer and reviewer. It can stop before spending a call when only a text response is available for a requested project change. A single page or report cannot stand in for a separate edit to an attached source file. For recognized edit targets Myrmia checks that the candidate includes a changed copy at each requested path or under the requested output name. Only the saved copies change. A byte difference cannot establish that the edit is correct. The optional paged document mode can return a named result but cannot run workspace writes. Myrmia stops before drafting or submitting if the job requires both. Output recognition covers a limited set of phrases. Inspect the recorded requirements and the actual answer. A model verdict does not certify that the result fulfills the request.

With comparable timing history, the board and Client skip optional OpenJev advice to preserve time for planning and execution. An incomplete optional draft can be discarded if a reviewed answer is still feasible. The original failure stays in the trace. A user-requested board draft always stops for review or an error. A change to the original job, such as an extra assignment or a different reading fraction, can affect what fits after drafting.

Direct file instructions such as “Read the attached main.py” require the named input before drafting. A question about how to read a file can still be answered without attaching it. For a text question about a folder with omitted text ranges, Myrmia reserves a retrieval turn. When an assignment explicitly requests several omitted files, even with “Read only a.txt and b.txt”, it reserves a separate read per named file. Separate byte offsets share a reservation only if one page can cover them after adjusting for UTF-8 character boundaries. Each requested position must appear in the model’s actual input. These checks do not establish complete reading or correct interpretation. It expects a worker to read source text before the answer can pass. For parallel folder work, a worker spends a continuation when it needs one. Siblings can use the balance while final checks stay reserved. A single read cannot establish that every relevant range was used. The record shows what the model actually saw.

For an ordinary submission Myrmia assumes one local service slot per endpoint. A local OpenAI-compatible registration with the endpoint omitted shares capacity with an explicit `http://127.0.0.1:1234/v1` registration. If you replace the selected worker’s adapter, model, provider, endpoint or price while a prompt is queued, Myrmia stops before using the changed worker. Submit a new request to use the replacement.

In Python, set `Client(service_slots=2)` only if the service really has two independent slots. The controller also accounts for shared worker threads across endpoints. When only some operations have timing estimates, it reserves their conservative durations and shares the remaining time among the unknown operations. The allocator compares required calls and any available role timings. It needs three completed samples for a role. Within the latest 96 observations for the profile, the conservative estimate uses the longest elapsed time, including interrupted attempts, plus 25 percent. It reserves at least 0.1 seconds per measured operation for dispatch even after very fast cached responses. A measured operation below 0.25 seconds can get extra time after acquiring a single service slot if there is unmeasured work and no competing reservation, earlier unknown work or dispatched sibling. This takes up to 1 percent of the unmeasured operations’ spare time for that allocation, bringing the current window to at most 0.25 seconds. It covers both dispatch and service. Queue limits, known costs and existing deadlines still apply. Without a supported estimate it divides the remaining time among mandatory operations after a small saving allowance. An early finish frees time for later calls. The trace records the estimate, queue wait, time allowed, sends and outcomes. These are provisional cutoffs. Endpoint, model, platform, request size and slot count help group timings. Changes in server load or configuration can invalidate them. A timeout stops local waiting. The server may still be working. After an interrupted request, Myrmia waits within the budget when the service reports that it is busy. Unknown occupancy blocks reuse. HTTP 502 and 504 gateway errors also require an idle check before reuse. The last available planning turn asks for a plan based on the visible evidence and its gaps.

## When a worker asks you

Describe any choice that needs your input in your normal request. For example, “Check with me before combining two issue categories.” Writers, integrators and repair workers can return one standalone question through the chat adapter. Planners, section readers and checkers cannot answer on your behalf. A question in ordinary prose does not pause a run. Check the actual result. The model may overlook a request to consult you.

* A **clarification** supplies information relevant to the whole job. All reopened assignments and checkers can see the answer. Existing project source selection checks still apply.
* A **permission** asks about a specific step inside an existing assignment. Approving sends the scoped decision and quoted proposal to the assignment and its reviewer. The integrating owner may see a child's decision. Other children receive no approval. The explanation stays in the local record. Later changes to the relevant guidance or selected inputs invalidate that consent for future prompts.
* A **changed brief** supplies revised instructions. A child change applies to its assignment and the integrating owner. A root change reaches all workers. Use a new submission for different selected inputs, edit targets or deliverables.

The first pending question stops work. In-flight replies may still cost calls. The original attempt remains recorded. After an answer Myrmia rechecks the assignments within the remaining limits. No answer authorizes a new tool, access to more files, cloud spending or an extension. These decisions guide the model. They cannot enforce the meaning of its output. Deny an unclear proposal and start a new request. See the [Python examples](python.md#answer-a-pending-question), [CLI](cli.md#answer-a-stopped-run) or [board](board.md).

New submissions teach the model the typed question format when space permits. A `decision_hint_omitted` event marks limited space. The parser still accepts typed questions before writes. Earlier submission versions retain their original format. Myrmia never infers permission from the wording of an ordinary clarification.

Check the exact wording before approving. If a single permission offers either of two actions, approval cannot tell the model which one you prefer. Deny it and start a new request with the choice spelled out. If the model repeats a question, the earlier approval does not answer the new one. Verify the result yourself even when Myrmia passes it. In a local test a checked agenda ended with a five-minute buffer despite a request to finish with readings.

## Handle limits and failures

By default, you have 16 calls and 10 minutes. Flash, text planning and project page calls count toward the limit. The timer includes planning. Text requires at least two calls and a browser test at least three. Allow more for long documents, tools and repairs. Set `max_calls=None` or `deadline=None` to remove a limit.

Retry and repair limits still apply after you resume a task. Myrmia counts reservations in event order so a clock adjustment cannot reset these limits. To change an individual child’s source restrictions or deliverable, start a new request. Guidance can clarify the existing assignment.

If a plan is unreadable, Myrmia can try the original task with review. A failed planning request or invalid input can raise `ValueError` before a run starts. If review stops without an accepted answer, catch `myrmia.PromptError`. Use `error.status` to inspect the outcome and `client.run(error.run_id)` to [reopen the job](python.md).

Only one process can manage a state directory. If the board is running separately, stop it or use another `state_dir`. Keep stored prompts, files and results private.

## Plug into an existing chat client

Start `myrmia chat-server` in a terminal. Use the base URL `http://127.0.0.1:8378/v1` and model ID `myrmia` in a local client. Try this in a second terminal.

```sh
curl -s http://127.0.0.1:8378/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"myrmia","messages":[{"role":"user","content":"Return only the uppercase initials of Botanical Atlas. Omit punctuation."}]}'
```

Read `choices[0].message.content`. The client should allow time for several calls. The endpoint supports `GET /v1/models` and a small subset of Chat Completions. Send text messages in order with the final user message last. A multi-turn conversation is rendered into one text prompt. Its role labels are context, without separate system-message enforcement. The rendered prompt must fit 16,000 characters. The service accepts `stream=false` and rejects unsupported parameters, tools, media and streaming. Send the complete history with each request. A failed review returns HTTP 502 with the run ID.

Use this unauthenticated loopback endpoint on a trusted computer. Any local process can submit requests. Only the server operator can choose the worker and allow paid calls. The limits apply per request. Use Ctrl+C to stop serving.
