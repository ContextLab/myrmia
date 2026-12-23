# A simpler way to follow a submission

[Start with the theater request](../../../docs/_static/walkthrough.html#theater/0/start). In **Step by step**, **Next** opens each call's inputs, response and changes in turn. **Overview** puts the three parts together. The guide contains 45 submissions and 139 calls. The separate [two-operator reader](../operator-return/walkthrough.html#A4/0) has 12 submissions and 26 calls. Six stopped before any model call. It uses the earlier controls.

* **Inputs** identifies the model and node, files, function tools and commands in the messages. Use **Go to exact prompt** for the transcript. In Overview, open **Exact prompt** once to keep the messages open as you advance. **Request details** contains the original user prompt, identifiers and raw model request.
* **Response** shows the public reply, including any tool requests. A request to write a file is only the first step. Follow [the theater writer](../../../docs/_static/walkthrough.html#theater/2) to find the two write confirmations.
* **Changes** separates shared storage, other nodes, changes to the active task, artifacts, records and other activity. Open the underlying records to inspect the sequence. [What happened next](call-navigation.md) opens the next call or the user outcome with any available downloads. The [layout plan and checks](steps.md) explain the scope.

## What readers asked for

Open on the user's actual words. At each step identify the model and node, prompt, accessible files and tools, exact response, changes to shared storage, other nodes and artifacts, other records, and a clickable next step. Keep commentary separate. No assistant edits to the run.

## Evidence and design

The README offers eleven separate reports. The paired report starts with an experiment code, compares settings before showing the reply and can require opening an entire task snapshot to interpret a child. The new first link should work offline, in the built docs and from a checkout. Keep the existing complete reports and board intact. This change focuses on making the recorded examples readable. It does not change the harness or the evaluation.

1. Use five actual submissions, 24 Qwen calls, in recorded send order. Start with the baggage display (line-review r2A), plus the same request with a different reviewer prompt (r2B), a postcard with one shared note and three failed operations (r7B), two garden tour children (route-agreement e3A) and two theater writes (child-assignment theater). These purposefully selected examples show distinct operations and outcomes. They estimate no success rate. Identify experimental settings in provenance.
2. Generate one deterministic HTML file in docs/_static from the three saved reports via their Python readers. No network, private state, inference or new grading. Preserve every message in order including prior replies and tool results. Expand full prompts in place, accessible in a single click. Include raw dispatch, reply, settings, operations and run records for inspection. Separate verified input text, draft text, scratchpad, command instructions, tool schemas and user attachments. Show requested and reported model, role and task. Display exact public reply and tool requests by default. Do not infer private reasoning.
3. Use fixed reviewed descriptions for these archived calls tied to source digests and checked against receipts. Match calls by unique ID. Validate ordering and role, workspace commands and receipts in their actual intervals, name any indirect match. Use the line study's verified timeline. For other studies check the task, attempt, order and recorded times of drafts, reviews and publication, avoid claiming causation from proximity. Distinguish requested writes, tool receipts, staged files, partial child publications and final downloads. Mark absent evidence. No advance disclosure of later outcomes in a call. Show service time as an additional effect. Give each step a named Next button, Back, a step index and browser history. Finish with actual recovered outputs or explicit absence and a way to try another example.
4. Test the build against all source records and deliberate mismatches. Exercise every step offline in Chromium at phone and desktop widths, including keyboard, prompt expansion, navigation, response and effects accuracy, downloads and errors. Inspect representative screens. Verify strict docs and source packaging. Include a short reproduction guide and link the focused reader ahead of technical reports. Review the plan and implementation independently with fresh reviewers until clean, address findings before moving on, then commit and verify the pushed branch.

The five planners have no task ID. Label them as planning before node assignment. Use named destinations in navigation and allow readers to move between the two baggage runs. Keep the full message transcript available while moving from step to step. Identify the source report and case for each example.

Show intake filenames before planning. On each planner page distinguish the suggestion from Myrmia's accepted assignment and allocation. Explain the discarded suggestions in the line study, lowercase theater filenames fixed at intake and the rejected single-writer option in the garden tour. Expose intake, discard or retained suggestion, allocation, assignment and task creation events for comparison.

## Read or reproduce the examples

[Open the standalone reader](../../../docs/_static/walkthrough.html). On GitHub use Download raw file and open the saved HTML locally. Select **Exact prompt** once to keep messages open through subsequent calls. The transcript uses the model adapter's role labels. Myrmia can put its own instructions and tool feedback in a user message. The original request comes before call 1. Use the step menu to return there. The last page offers downloads only for files that were actually recovered.

| Example | Calls | Original study |
| --- | ---: | --- |
| Baggage display, original check | 4 | [r2A](../line-review/walkthrough.html#r2A/0) |
| Baggage display, JSON lines | 4 | [r2B](../line-review/walkthrough.html#r2B/0) |
| Theater | 4 | [theater](../child-assignment/walkthrough.html#theater/0) |
| Garden tour | 7 | [e3A](../route-agreement/walkthrough.html#e3A/0) |
| Postcard | 5 | [r7B](../line-review/walkthrough.html#r7B/0) |

### Exploring the writer study

* [r1A · Weaving pattern](../../../docs/_static/walkthrough.html#writer-r1A/0/start) shows the writer reading an empty scratchpad. On step six, open **Review feedback in this prompt** and **loom.txt · draft to revise** to compare the earlier file with the revision.
* [h2A · Lanterns](../../../docs/_static/walkthrough.html#writer-h2A/0/start) shows a question saved for the user. [h6A · Museum](../../../docs/_static/walkthrough.html#writer-h6A/0/start) shows a question that never reached the user. On the last step, **Same request** opens the other setting.
* [r5A · Hiking study](../../../docs/_static/walkthrough.html#writer-r5A/0/start) shows why publication alone cannot establish correctness. On the last step, open **Independent assessment after the run** to see how the readers scored it.

The [extension plan](extension.md) describes the checks. IDs starting with `writer-` select the writer study. A uses original instructions. B requests the experiment. On two B submissions Myrmia followed a different route and kept the original instructions. Each writer call identifies what it received.

Run these commands from the source tree. The last two commands require Playwright and Chromium.

```sh
python -m benchmarks.guided
python -m unittest tests.test_guided
python -m tests.guided_browser
python -m tests.focus_browser
```

The generator pins the four archive digests. It checks file contents, task and attempt identifiers, matching tool receipts, and the order of replies and changes for these serial calls. The short titles and explanations are annotations. Each call exposes the raw submission events starting at its send and the run events recorded after its reply up to the next send or the end. This grouping alone cannot establish causation. Notes and project reads lack a call ID and are matched by role, command and interval. These checks depend on the saved records. They do not measure network traffic, reveal private reasoning or generalize to concurrent dispatch. The reader uses the published examples only. Use the board for your own runs.
