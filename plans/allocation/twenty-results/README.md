# What reached the caller on 20 new tasks?

**Both Myrmia builds delivered 13 correct solutions in 20 starts.** The updated build returned one more wrong answer and raised one useful clarification. Direct Qwen delivered 16 correct solutions with one call per task. This is a small local diagnostic with different prompts and budgets. It cannot establish which approach works better at equal cost.

[Open the interactive report](index.html) or [compare all 60 starts](index.html#index). Each walkthrough starts with the user request. Select a condition and numbered call for the actual messages and reply. Expand the decision, settings, task states or chronological events for details. Commentary and grading are optional. Download one attempt as JSON or read [all observations](observations.json).

| First caller experience | Direct | Strict v3 | Updated v4 |
| --- | ---: | ---: | ---: |
| Correct solution | 16 | 13 | 13 |
| Wrong or noncompliant solution | 4 | 2 | 3 |
| Clarification via exception | 0 | 0 | 1 |
| Other exception, no normal return | 0 | 5 | 3 |
| Total normal returns | 20 | 15 | 16 |
| Correct on six requests with files | 5 | 2 | 3 |

**No approval used the new blank-line allowance.** The offline replay of all 16 scoped sequences produced the same decisions, send counts and outcome types under both parsers. This sample adds no live evidence about whether the spacing change helps. The [earlier controlled replay](../verdicts.md#step-1-results) still shows why the change was made.

## Where the builds differed

The updated build gained three correct deliveries and lost three. Ten requests succeeded on both, four on neither. Each difference below came with a change in what the model wrote. Each task ran once per condition without a fixed sampling seed.

* **Gained 01, 04 and 11.** The strict checker used answer text where a quote from the request was required on [tote handles](index.html#01/reference/3) and [scanning time](index.html#04/reference/3). The updated reviews used the original requests. On the rental order, compare the [flattened Markdown](index.html#11/reference/3) with the [short exact quote](index.html#11/candidate/3).
* **Lost 02.** The [updated checker](index.html#02/candidate/4) approved 19.5 L in the last line while leaving 1.875 L in the headline. The [strict checker](index.html#02/reference/4) requested a repair. The same updated reply passes the strict reader on replay. Both planners initially shared the literal example note “finding”. That note supplied no calculation.
* **Lost 09.** Both planners prescribed counting full blocks per book without evidence. Both checkers caught the missing scoring rule. The [strict repair](index.html#09/reference/4) delivered both labeled answers after review. The [updated repair](index.html#09/candidate/4) asked which rule to use, including both correct totals. Both graders scored the blinded text correct. The first caller saw a decision request through `PromptError` with no artifact. Continuing would require one user decision. No answer was supplied to Myrmia.
* **Lost 18.** Both writers missed a no-show, then repaired it. The [strict recheck](index.html#18/reference/5) quoted the revised Print section exactly. The [updated recheck](index.html#18/candidate/5) omitted the Markdown around the label. This was an ordinary review outside the spacing rule.

Two further correct drafts per build were lost. On [12 strict](index.html#12/reference/3) free-form calculations followed PASS. On [14 strict](index.html#14/reference/3) there was no verdict. On [12 updated](index.html#12/candidate/3) and [14 updated](index.html#14/candidate/3) the checker quoted the source instead of the answer. Across the two builds, **all eight non-question exceptions followed correct drafts**. Two exceptions still exposed useful information. Strict 12's error message included the 16-pack calculation. Strict 14's quoted both routing instructions and deadlines. Both appeared as null in blind grading and scored zero under the frozen first-return rule. The viewer shows each full exception. No return was recovered by hand.

## What the calls show

* **A valid review format can still approve a bad answer.** Both builds assumed every postcard got the lower price on [07](index.html#07/candidate/3). The [explicit shop policy](index.html#08/candidate/3) removes that ambiguity. Direct 07 earns credit under the key for both labeled calculations, though it ends with an unsupported preference for one. Removing that credit would give direct 15/20. Both builds also approved [board updates](index.html#19/candidate/3) of 77 and 76 words respectively against a limit of 75. Both planners supplied the claim about weekday users to the writer and checker. Saturday-only sampling makes selection bias plausible. It does not establish underrepresentation of weekday users. The direct version omitted the count specified in the key and claimed no weekday users participated.
* **Repairs sometimes mattered.** The [updated reading challenge](index.html#10/candidate/2) shows six plus nine reported as twelve, caught, corrected and confirmed. Both builds also fixed errors in [percentages](index.html#03/candidate/3) and [file sizes](index.html#05/reference/3). The [radio schedule](index.html#16/candidate/1) shows why we separate plans and drafts. The planner retained a replay, as did direct Qwen. The actual writer excluded it.
* **Document handling was exercised once per build.** The [9,600-byte handbook](index.html#13/reference/1) produced a single child covering the entire file. On strict, a bare `{"list":0}` became a proposed answer, the reviewer rejected it and the repair used the accepted tool syntax before writing a usable checklist. The [updated route](index.html#13/candidate/2) went straight from summary to checklist and review. Neither run establishes large-collection performance. No other task created a child. Across all 40 harness starts the original attachments matched their stored bytes. The lost answers above point to review handling even after a writer had the facts it needed.

## Verification and grading

| Count | Strict | Updated |
| --- | ---: | ---: |
| Correct starts on scoped / ordinary / document routes | 5/8 · 7/11 · 1/1 | 5/8 · 7/11 · 1/1 |
| Scoped checks, including rechecks | 11 | 9 |
| Scoped rechecks with earlier drafts | 3 | 1 |
| Correct / wrong proposed answers | 18 / 8 | 17 / 8 |
| Unsupported model approvals per model approval | 6/19 | 7/19 |
| Wrong objections per model check | 0/27 | 0/24 |
| Valid objections / unclear judgments | 7 / 1 | 5 / 0 |
| Harness PASS / FAIL / NO VERDICT events | 16 / 7 / 5 | 17 / 5 / 3 |

The scoped route requires evidence about the rule behind a quantitative answer. It applied to 01, 02, 04, 06, 07, 08, 09 and 10 on both builds. The ordinary route includes the other tasks except document task 13. Harness event counts include one automatic summary receipt per build. Model checks exclude those receipts. The bare list request in strict 13 counts as a malformed tool request excluded from writer totals even though its rejection counts. Updated 09's clarification counts as correct writer content. On direct calls, 16 of 20 proposals were correct.

The graders agreed on all 60 blind scores. Removing metadata meant showing the decision text alone on updated 09 and null for other exceptions. The scoring decision on 09 above is the only change to a blind grade. The reviewers disagreed about six approvals, on both versions of 03, 05 and 18. Each reviewer pair recognized a real correction labeled DISMISSED. One credited the revised result and the other judged the entire review. I counted all six reviews as unsupported. All six received the objection without the earlier draft. The four scoped rechecks received earlier drafts and labeled the corrections FIXED. These are different tasks, so this comparison does not isolate the effect of prior drafts.

We scored ordinary syntax and quote-location defects separately from substantive judgment. On [strict 12](index.html#12/reference/3), the arithmetic review was sound. Its aside incorrectly placed a checker instruction inside the mailing file. Both graders flagged that attribution error. It did not supply a premise for the arithmetic, so it did not change the support grade. A false disposition, a false premise for the answer or missing proof for a requested point did count against the review.

The other unsupported approvals cover the five wrong publications, plus [strict 10](index.html#10/reference/5) attributing the grouping rule to the rate alone and [updated 13](index.html#13/candidate/4) quoting proof for only two of four requested items. Both answers were right. In updated 13 the summary also used 84 words including its heading against a requested 80. The final 86-word checklist met the user's 90-word limit.

## All first outcomes

Direct alone succeeded on six tasks against strict and four against updated. Strict alone succeeded on three against direct, updated on one. Absent means no returned solution or useful question. Select a cell to start at the first model call.

| Request | Direct | Strict | Updated |
| --- | --- | --- | --- |
| 01 · Tote handles | [Correct](index.html#01/direct/1) | [Absent](index.html#01/reference/1) | [Correct](index.html#01/candidate/1) |
| 02 · Iced tea dispenser | [Correct](index.html#02/direct/1) | [Correct](index.html#02/reference/1) | [Wrong](index.html#02/candidate/1) |
| 03 · Free throw practice | [Correct](index.html#03/direct/1) | [Correct](index.html#03/reference/1) | [Correct](index.html#03/candidate/1) |
| 04 · Photo scanning shift | [Correct](index.html#04/direct/1) | [Absent](index.html#04/reference/1) | [Correct](index.html#04/candidate/1) |
| 05 · Camera archive quota | [Correct](index.html#05/direct/1) | [Correct](index.html#05/reference/1) | [Correct](index.html#05/candidate/1) |
| 06 · Mural paint estimate | [Correct](index.html#06/direct/1) | [Correct](index.html#06/reference/1) | [Correct](index.html#06/candidate/1) |
| 07 · Postcard order | [Correct](index.html#07/direct/1) | [Wrong](index.html#07/reference/1) | [Wrong](index.html#07/candidate/1) |
| 08 · Postcard order with shop policy | [Correct](index.html#08/direct/1) | [Correct](index.html#08/reference/1) | [Correct](index.html#08/candidate/1) |
| 09 · Reading challenge | [Wrong](index.html#09/direct/1) | [Correct](index.html#09/reference/1) | [Question](index.html#09/candidate/1) |
| 10 · Reading challenge with club rule | [Correct](index.html#10/direct/1) | [Correct](index.html#10/reference/1) | [Correct](index.html#10/candidate/1) |
| 11 · Extra display stands | [Correct](index.html#11/direct/1) | [Absent](index.html#11/reference/1) | [Correct](index.html#11/candidate/1) |
| 12 · Mailing the spring issue | [Correct](index.html#12/direct/1) | [Absent](index.html#12/reference/1) | [Absent](index.html#12/candidate/1) |
| 13 · Sunday at Mill Yard | [Correct](index.html#13/direct/1) | [Correct](index.html#13/reference/1) | [Correct](index.html#13/candidate/1) |
| 14 · Where to send the proofs | [Correct](index.html#14/direct/1) | [Absent](index.html#14/reference/1) | [Absent](index.html#14/candidate/1) |
| 15 · Museum label import | [Correct](index.html#15/direct/1) | [Correct](index.html#15/reference/1) | [Correct](index.html#15/candidate/1) |
| 16 · Radio station rundown | [Wrong](index.html#16/direct/1) | [Correct](index.html#16/reference/1) | [Correct](index.html#16/candidate/1) |
| 17 · Consecutive status runs | [Correct](index.html#17/direct/1) | [Correct](index.html#17/reference/1) | [Correct](index.html#17/candidate/1) |
| 18 · Workshop attendance reconciliation | [Wrong](index.html#18/direct/1) | [Correct](index.html#18/reference/1) | [Absent](index.html#18/candidate/1) |
| 19 · Tool library trial | [Wrong](index.html#19/direct/1) | [Wrong](index.html#19/reference/1) | [Wrong](index.html#19/candidate/1) |
| 20 · Bus stop move | [Correct](index.html#20/direct/1) | [Correct](index.html#20/reference/1) | [Correct](index.html#20/candidate/1) |

## Calls, time and cost

| Recorded measure | Direct | Strict | Updated |
| --- | ---: | ---: | ---: |
| Calls / application messages | 20 / 20 | 77 / 102 | 71 / 94 |
| Plan / solve / integrate / repair / verify sends | — | 21 / 20 / 1 / 8 / 27 | 21 / 20 / 1 / 5 / 24 |
| Starts with repairs / rechecks | — | 7 / 7 | 5 / 4 |
| Calls per start, range | 1 | 3–7 | 3–5 |
| First outcomes, summed seconds | 250.11 | 2,155.10 | 1,737.74 |
| Median seconds per start | 10.73 | 93.15 | 75.97 |
| Input tokens | 4,888 | 49,728 | 41,948 |
| Generated tokens | 3,801 | 25,337 | 24,158 |
| Estimated public reply tokens | 3,781 | 9,548 | 8,508 |
| Generated minus public estimate | 20 | 15,789 | 15,650 |

The 168 sends all confirmed the recorded model, reported usage and ended with stop. No blocked starts, cache hits reported, overflows, timeouts, call-limit or generation-limit stops occurred. All 31 normal harness returns matched reopened text. First-outcome time includes observer and client setup inside each attempt. It excludes server launch and subsequent artifact checks. The nine server launches took 232.11 seconds in total. Freeze through final token counting took about 73 minutes. Local model fees were $0. Time and electricity were real costs.

The same tokenizer counted public reply text after the experiment. The remainder can include framing and hidden reasoning. It is **not an exact reasoning count**. The direct and ordinary writer requests asked for no reasoning. Myrmia used automatic role-specific limits, including a separate reasoning allowance for checkers. See generation settings and the actual payload on each call. Token totals and wall time describe these particular runs. There is no equal-compute or paid-cost comparison.

## What to investigate next

Keep allocation on hold. First test whether checkers can identify the exact answer passage and the separate supporting source, catch conflicting headlines and verify word limits. Use the recorded failures as controls, retain the current evidence requirements, and check new requests independently. Include repaired answers where the reviewer lacks the original draft. Nothing here justifies accepting a loose quotation or equating a successful parse with correctness.

The broader [practical program](../../practical-implementation.md), [equal-budget comparison](../../practical-evaluation.md) and [published benchmarks](../../published-benchmarks.md) remain open. These short authored tasks do not establish performance on app development, research, literature review, proof, long collections or other extended workflows.

## How the comparison worked

Three independent authors supplied [20 requests, file contents and grading criteria](cases.json). Tasks 01–06 cover multi-step calculations, 07–10 pair ambiguous rules with explicit ones, 11–14 require attached evidence, 15–16 require exact transformations, 17–18 cover code and data, and 19–20 require summaries from multiple sources. The [original protocol](protocol.txt) is a byte copy of the pre-run document including its execution notes. Links in that snapshot were relative to the [plan](../verdicts.md). The [freeze record](freeze.json) fixes order, builds, server options and input hashes. Only the request and files went into the task. No model saw a grading key.

* **Direct** used a single user message with the untouched request followed by each full file between named boundaries. Temperature was 0.2, reasoning off, output limit 4,096, timeout 600 seconds. No tools or second turns.
* **Strict** used `e9a8b75` and **updated** used `ef3a3cb`, in separate Python 3.12.16 environments from git archives. Each had one initially empty state reused across its blocks and one registered local worker. The observer called public `Client.ask` with the request, files when present, worker and `sole_model=True`. Default limits were 16 calls and 600 seconds. Myrmia wrote its own prompts and controlled planning, access to evidence, reasoning, checks and repairs. A model proposal can differ from the work Myrmia actually scheduled. Read the assignments and event sequence alongside the calls.
* **Execution** used one local llama.cpp server at a time on CPU with eight threads, one slot, 32,768 context, prompt caching and warmup disabled. Each condition in each block got a fresh server. Order rotated from direct/strict/updated to strict/updated/direct to updated/direct/strict. There was no competing model run, manual intervention, answered clarification, forced split, retry or substitution. Generated code received static review only.
* **Model** was the same local `Qwen4-35B-A3B-Q4_K_M.gguf` throughout. The server reported **56,376,690,560 parameters** despite the 35B filename. Treat the filename as an identifier. File size and modification time were checked on each launch. The freeze includes a server executable digest and no weight digest. The report shortens the local model path to its basename, including in the shared note inside six task 02 messages (strict calls 3–6 and updated calls 3–4). Other application message text and public replies are preserved. Hidden reasoning and server-side template expansion are outside the capture. The mock replay checks the published request payloads after substituting the original worker ID for the mock ID in that note.
* **Scoring** used two fresh graders per block. Each read the request, full files and key, with replies shuffled per task and stripped of condition metadata. They saved blind scores before inspecting process packets. Style and missing answers can still give clues. Both then inspected individual messages, replies, decisions and reopened outputs. Plans, notes, intermediate summaries and tool requests are separate from proposed final answers. Word limits use whitespace-delimited words including headings. Commentary and grades were added after capture. The viewer retains both original assessments and adjudications.
* **Comparison** counts the first outcome on every start. A correct draft that never reaches the caller earns zero. A question requires user effort and is reported separately. A model can approve a correct result with unusable syntax, or submit a valid approval for a wrong answer. Substantive support, review parsing and delivery are assessed separately. A wrong disposition of a valid objection counts against the review even when the corrected answer is good.

## Reproducing the checks

Run from the repository root with Python 3.12 and assertions enabled. The first two checks need only the standard library. The replay uses the project's test environment with mocked model replies. The optional UI check needs Playwright and Chromium. None sends a request to a model.

```sh
python3.12 benchmarks/twenty/audit.py
python3.12 benchmarks/twenty/summary.py
MYRMIA_OPENJEV=off python3.12 benchmarks/twenty/replay.py
python3.12 benchmarks/twenty/browser.py
```

[Public observations](observations.json) include inputs, outcomes, grades, events, calls and reopened text. The audit compares these with the frozen inputs, checks order, limits, identities, usage and decisions, and reconstructs the HTML from the records. Local cross-checks also compare the captured submission events with the original database and the attached files with their stored bytes. The public audit tests internal consistency. It cannot authenticate a local run independently.

[Launch](../../../benchmarks/twenty/launch.py) and [observation](../../../benchmarks/twenty/observe.py) are the exact study scripts. A separate live replication would require an empty working directory with those two files, the snapshot renamed `protocol.md`, and the case arrays split by ID into `numbers.json` (1–10), `sources.json` (11–14 and 19–20) and `transform.json` (15–18). For each of `reference` and `candidate`, use the corresponding commit archive, a `revision` file containing its full hash and newline, and its own installation under `env`. The launcher takes absolute paths to the GGUF file and llama-server in that order. A new run would need independent scoring and may produce different replies. The [exporter](../../../benchmarks/twenty/report.py) takes the private capture directory and adjudicated annotations as input. The published records already contain those annotations. Keep new runs separate from this fixed report.

## Report review

Fresh readers checked the first-outcome table, support judgments, prompt fidelity and replay. Follow-up changes kept grades behind an optional panel in each walkthrough, documented the six shortened paths and the two informative exceptions, and clarified which assumptions originated in plans. The audit now compares the final writer reply with the return and reopened text, cross-checks token totals against the submission meter and checks the exception messages. None of these changes affected the live trials or the grades.

The browser check exercised both 390- and 1,120-pixel widths. At each width it compared all 60 downloads, 216 application messages, 168 public replies and 51 model decisions with the records. It also checked keyboard navigation and page width with the details open. The source archive passed the evidence audit and scoped replay.
