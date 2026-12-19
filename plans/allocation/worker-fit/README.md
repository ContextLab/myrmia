# Did more room for reasoning help?

**In the off-versus-high test, the answer stayed correct and the response targets stayed fixed. Higher reasoning more than doubled the time.**

The separate 32-attempt comparison tested whole builds. The candidate used the default `auto` setting for Qwen throughout. Each build delivered zero fully usable answers in eight primary Client attempts. The candidate published one answer that reopened successfully but failed its rubric. The reference published none. On the board, each build produced one reviewable draft in four attempts. Both drafts needed human judgment.

* [Compare reasoning off and high](dial.html). On the same short inventory request the local Qwen worker got 27 both times. The higher setting took 67.65 seconds versus 31.19 and generated 842 tokens versus 171. This separate experiment used an intermediate build. See the [settings and 26 adapter probes](probes.md).
* [Inspect the answer Myrmia approved](tram.html#candidate-main-10). Start at the original prompt. Follow the writer, failed check, repair and second check. The last checker identifies a consequential ambiguity and passes the answer anyway.
* [Watch the Figure 8 split](figure.html#candidate-main-02). The planner now sees notebook code and a figure caption. One child spends seven calls requesting more code. The other two children get no findings from it.
* [Check the source budget](claim.html#candidate-main-08). A reader spends almost all of its allowance processing the question and passage. The entire run stops after 54 seconds.

[Observation data](observations.json) · [Previous comparison](../repeat/README.md) · [Evaluation plan](../../planning-and-resources.md#5-show-what-happened-and-measure-the-change) · [Configuration and cost estimates](../../../docs/prompt.md#how-the-budget-works)

## First outcomes

The total for each row is elapsed seconds inside the observer, including setup. Startup means the default Gemma service failed to initialize Metal. Draft limit means generation stopped at 1,800 tokens. Neither is a ten-minute deadline. Defaults yielded 0/4 usable Client answers and 0/2 board drafts per build. Fixed yielded 0/4 usable answers and 1/2 board drafts per build. Every start counts.

| Cell | Request | Interface | Selection | Reference · s | Candidate · s |
| --- | --- | --- | --- | --- | --- |
| 01 | Figure 8 | Client | Default | [Startup · 31.44](figure.html#reference-main-01) | [Startup · 29.25](figure.html#candidate-main-01) |
| 02 | Figure 8 | Client | Fixed | [Draft limit · 122.95](figure.html#reference-main-02) | [3 child timeouts · 464.70](figure.html#candidate-main-02) |
| 03 | Figure 8 | Board | Default | [Startup · 26.84](figure.html#reference-main-03) | [Startup · 26.05](figure.html#candidate-main-03) |
| 04 | Figure 8 | Board | Fixed | [Draft limit · 115.98](figure.html#reference-main-04) | [Invalid subtask · 91.86](figure.html#candidate-main-04) |
| 05 | Alignment | Client | Default | [Startup · 20.72](app.html#reference-main-05) | [No edit route · 0.25](app.html#candidate-main-05) |
| 06 | Alignment | Client | Fixed | [Deadline · 600.25](app.html#reference-main-06) | [No edit route · 0.26](app.html#candidate-main-06) |
| 07 | Research | Client | Default | [Section too small · 0.24](claim.html#reference-main-07) | [127 calls required · 0.26](claim.html#candidate-main-07) |
| 08 | Research | Client | Fixed | [Draft limit · 118.31](claim.html#reference-main-08) | [Reader timeout · 54.41](claim.html#candidate-main-08) |
| 09 | Tram | Client | Default | [Startup · 26.59](tram.html#reference-main-09) | [Startup · 22.46](tram.html#candidate-main-09) |
| 10 | Tram | Client | Fixed | [Draft limit · 89.70](tram.html#reference-main-10) | [Failed rubric · 208.86](tram.html#candidate-main-10) |
| 11 | Tram | Board | Default | [Startup · 23.42](tram.html#reference-main-11) | [Startup · 23.74](tram.html#candidate-main-11) |
| 12 | Tram | Board | Fixed | [Draft · 78.58](tram.html#reference-main-12) | [Draft · 20.36](tram.html#candidate-main-12) |

### What did the user actually get?

[Tram 10](tram.html#candidate-main-10) returned Museum, Park, Abbey and Canal. Myrmia selected a single writer because the short question and both complete files fit. The first response contradicted itself about the reachable set. The checker caught that Quay was reached after three rides. The repair removed Quay, counted exactly four rides and excluded walking. The final checker approved the result, even though its own explanation said the meaning of the numeric field could change it. The saved 920 bytes matched the returned answer after reopening a copy of the state in a new Client.

The files do not label the first column. Combining all records is plausible if the numbers are tram lines. The answer silently makes that choice. Under the edition interpretation in the frozen rubric, edition 7 gives Abbey, Museum and Park. Edition 6 has no outgoing edge from Quay. A complete answer needed to surface the ambiguity. On [board 12](tram.html#candidate-main-12) the planner instead asserted that only line 7 counts as a tram. The files give no such rule. The [reference board](tram.html#reference-main-12) considered line numbers and proposed rereading the files. It displayed a minimum of nine calls with eight configured. Neither draft was approved or run.

### Did the workers have the evidence?

**Figure 8.** The reference fixed planner got file names and small text samples. It had neither the notebook body nor the plot. On [candidate 02](figure.html#candidate-main-02), the planner got the first 3,000 bytes of notebook source plus 3,000 bytes from the PDF text layer, including the Figure 8 caption. We checked the supplemental ranges against the saved views and outgoing prompts. The plot itself remained invisible. The notebook view was 12,776 bytes, compared with 493,192 bytes for the original notebook.

The planner created three children. The first asked for seven more 1,024-byte notebook pages. The last send extended to byte 10,168. The regression example had already given way to unrelated material. The seven tool results and subsequent sends are visible in the timeline. Counting only the single `source_read` event would miss most of that work. The second child got library excerpts. The third was supposed to synthesize findings but ran as an independent sibling with no findings from the first two. The checks also allowed adaptation advice to stand in for code. All three timed out with about 68, 85 and 106 seconds allowed on their final calls. Five calls and about 135 seconds remained. No code or verified location reached the user, so training counts and uncertainty bands could not be tested. [Board 04](figure.html#candidate-main-04) finished generating a plan but supplied a plain string where the parser expected a subtask with goal and check fields.

**Research.** The reference default stopped on section sizing. The fixed reference spent its draft allowance with only 1,626 bytes of front matter from the shorter paper. The new default estimated 63 reads, 62 merges, writing and review against a 16-call ceiling. [Fixed 08](claim.html#candidate-main-08) estimated nine reads, four merges, writing and review. It skipped the discretionary draft. The nine assigned ranges covered all 90,559 bytes across both papers, including the published challenge. Only the first 11,171 source bytes went to a reader. Its prompt had one copy of the question and requested at most 80 words.

The [last recorded prompt sample](claim.html#candidate-main-08-cpu) shows 100% processing at 50.43 seconds on a 53.90-second allowance. That left roughly 3.5 seconds for generation and transport. The send timed out. Myrmia stopped with 15 calls and about 546 seconds left because further work required that passage. The [previous build](../repeat/claim.html#candidate-main-08) sent all nine reads and timed out on every one. Neither approach produced an answer. A tree that fits the call limit may still take too long to read and check.

**Alignment controls.** The [reference fixed planner](app.html#reference-main-06) asked for a change plan. The assignment retained the original request but sent three analysis jobs at 80.61 seconds to one server slot. The workers missed the caption rendering code, denied a changelog heading present at line 49 and assumed test conventions after a partial listing. The checker caught the unsupported test claims. The repair asked for another file with no spare project calls. Two checks timed out at the deadline. Three text versions survived. The [candidate](app.html#candidate-main-06) identified the missing project-edit capability before contacting either model. Neither build produced a patch that could be tested.

## Separate diagnostics and Qwen-only attempts

**Repeat attempts.** On the reference, [Figure board 04](figure.html#reference-more-04), [tram Client 10](tram.html#reference-more-10) and [tram board 12](tram.html#reference-more-12) all stopped at 1,800 draft tokens. The first tram board draft had finished. On the candidate, [Figure 04](figure.html#candidate-more-04) proposed a script and one valid subtask. The board showed a minimum of nine calls with eight configured. [Tram 12](tram.html#candidate-more-12) dropped the invented rule but still ignored the ambiguity. [Tram 10](tram.html#candidate-more-10) took six calls. The checker initially left out Park. The first repair followed that advice. After another check and repair the answer included Park, recognized a possible line restriction and missed the edition question. Its claim that the paths cannot mix conflicts with its own Park example.

**[Strict Figure 02](figure.html#candidate-strict-02).** The planner proposed three children. Myrmia compared their nine-call minimum with three for a direct response. It had 15 calls left and no timing estimate for either. It rejected the direct option as “required split or unqualified direct route” and dispatched the split. No substitute split was needed. Eleven sends requested the same Qwen model. Eight replies confirmed its identity. The last three sends timed out without a returned identity, so end-to-end confirmation is incomplete. The scheduler counted short tool requests as solves. The first child’s initial request reused 3,647 cached input tokens and took 1.12 seconds, compared with zero cached tokens and 54.14 seconds on primary 02. The short observations lowered the allowance for substantial findings. The final three calls received 10.58, 13.23 and 16.54 seconds. All failed with about 478 seconds left at the stop. The timing rule uses 1.25 times the longest elapsed observation once it has three completed samples for the operation. An earlier timeout can raise that estimate for the next call.

**[Strict tram 10](tram.html#candidate-strict-10).** All four sends and replies matched Qwen. The model explicitly allowed transfers and gave the correct three stops under a 7-only restriction. It missed the interpretation under which 6 has no departure. The repair's table omitted Park but its final answer included it. The verifier acknowledged the inconsistency and still passed the answer. Both additional tram answers reopened byte for byte. Neither earned full credit. Both strict runs enforced one model across roles and bypassed OpenJev.

## Where did the generation allowance go?

Seven reference drafts stopped at exactly 1,800 generated tokens each, including three diagnostic repeats. Together they used 12,600 generated tokens. Only about 3,399 tokens appeared in their public text. The [reference tram Client](tram.html#reference-main-10) showed about 305 tokens from its 1,800. A bigger context window alone would leave that generation ceiling in place.

On the candidate, all 34 received replies ended normally. Eleven sends had no reply. The local `auto` setting requests extra thinking only for verification. Here is [primary tram 10](tram.html#candidate-main-10-cost) call by call.

| Call | Response target | Reasoning limit | Combined limit | Generated | Public text estimate | Remainder estimate | Seconds to reply |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Write | 4,096 | 0 | 4,096 | 571 | 570 | 1 | 34.73 |
| Check | 1,024 | 1,024 | 2,056 | 983 | 430 | 553 | 82.01 |
| Repair | 4,096 | 0 | 4,096 | 271 | 270 | 1 | 38.04 |
| Check | 1,024 | 1,024 | 2,056 | 905 | 279 | 626 | 53.74 |

Myrmia reserves the response first, then fits extra reasoning and eight delimiter tokens into remaining space. The server applies one combined generation ceiling. Either side can use fewer tokens, and a response can exceed its target. None of these replies reported an exact split. The remainder includes formatting and stop tokens. Even a writer with reasoning disabled shows a one-token difference.

After the servers exited, we retokenized all 55 public replies with the same local model and tokenizer on a fresh service. No new answers were generated. We used `Client.usage(retokenize=True)` on copied candidate states. The earlier traces lack the newer worker cost metadata. The API treated them as unpriced, so we counted those public replies directly with the same tokenizer after confirming model identity. The per-call panel shows these estimates. The project comparison changed several things together. Use [the paired example](dial.html) for an explicit off versus high setting.

## Resources and limits

| Group | Seconds | Sends / replies | Input / output tokens | Cached input | Queue / service s | CPU prompt / generation s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Reference primary | 1,255.03 | 25 / 18 | 27,507 / 16,995 | 11,067 | Unavailable | 246.04 / 824.06 |
| Candidate primary | 942.45 | 22 / 14 | 49,172 / 4,172 | 28,681 | 1.15 / 930.55 | 327.01 / 194.55 |
| Reference diagnostics | 252.43 | 3 / 3 | 2,973 / 5,400 | 2,961 | Unavailable | 0.37 / 248.80 |
| Candidate diagnostics | 333.73 | 8 / 8 | 12,391 / 5,519 | 5,802 | <0.01 / 330.19 | 89.92 / 240.06 |
| Strict 02 and 10 | 288.97 | 15 / 12 | 43,835 / 3,411 | 37,404 | 2.21 / 285.89 | 96.01 / 149.25 |

The batch took 52 minutes 20 seconds including setup. Local inference fees were USD 0. The service reported readiness at 31.09 and 30.84 seconds after startup. Tokens count received replies only. Cached inputs are part of the input count. Queue and service sum recorded application intervals. CPU columns sum completed prompt and generation timing pairs reported by the fixed server. These clocks overlap. The server logged at least 1,185 generated tokens for one interrupted Figure call outside the reply totals. Peak memory, energy, default server load, individual storage and tool times and full usage of canceled operations are unknown. Shorter elapsed time or fewer reported tokens cannot establish compute savings.

## What to test next

The [delivery checkpoint](../../planning-and-resources.md#5-show-what-happened-and-measure-the-change) remains open. Before expanding allocation, compare the same prompt and evidence under controlled reasoning levels. Track whether verification catches contradictions and carries answer-changing assumptions to the user. Separate fast tool commands from substantive answers when predicting time. Measure passage processing before sizing a document tree. Keep a failed attempt visible when testing a different schedule.

## How to inspect or reproduce the observations

1. Each page starts with the original request. Choose an attempt. Compare the submitted goal and source manifest with the interface inputs, then follow a task to its actual messages, tool results, replies, saved versions or errors. The per-call panel links back to each send. Optional commentary was added after the stop. Downloads contain observation data and digests. The full application messages are in the HTML. The model directory is omitted and the local project folder is shown as `input`. Payload digests use the displayed JSON. Raw databases, screenshots and logs stay local.
2. Use the [frozen cases and source material](../../stage-0/README.md#what-the-evaluator-supplied) and [selection protocol](../README.md#reproducing-the-comparison). The detailed grading sheets stayed outside the worker inputs. They call for usable Figure 8 code or a verified location, functioning alignment controls, an evidence-based assessment of the published claim and challenge, and tram answers that handle the missing edition. Clean Python 3.12.11 installs of `403151b6984e229b19c7ec49ba44b6daef9ca8f7` and then `ea066af881dffaa5e318be2582c34346a06797e2` used the same three observers. Run 01–12 in order, followed by 04, 10 and 12, with fresh state every time. Then run candidate 02 and 10 with only `sole_model=True` added. The 32 starts allowed 320 minutes plus 60 minutes overhead, 15 GB and USD 0. Review was budgeted at five minutes per record per reader, up to 20 minutes for long traces.
3. Use Client.ask with a folder for nested projects and files for flat text. Allow 16 calls and ten minutes. On the board register a worker, attach the materials in Chromium and click Draft once with eight calls and ten minutes. The observer gave no hints, approval, extra prompts, manual repairs or retries. Attachment hashes matched in every submission. The Figure board normalized CRLF to LF. The browser's HTTP 400 on draft failure wrapped the underlying error. At least two independent readers per observation checked original requests, internal calls, tool results and user outcomes against the frozen rubrics.
4. The host was an Apple M2 Max with 96 GiB unified memory. Default used Client discovery or the first eligible local Ollama worker on the board. Both selected Gemma 4 31B. Ollama was left as found. Fixed used the only worker at `http://127.0.0.1:18543/v1` with OpenJev off. Ollama’s bundled llama-server ran on CPU, four threads, one slot, 32,768 context, no warm-up, fresh per build. Cache could persist within a build. No competing model experiments ran on that service. Offline tests, analysis and reviews overlapped the comparison. Load varied. The fixed file and metadata say Qwen4-35B-A3B Q4_K_M. The server reports 56,376,690,560 parameters. Weight provenance and the count remain unverified.

These are whole-build observations on exposed examples. They cannot isolate changes in model ability, prompt quality or scheduling. We have no demonstrated successful alternative schedule under identical constraints, so the avoidability of each stop remains unknown. Actual owner effort and acceptance are unknown. The [independent evaluation and published benchmark plan](../../practical-implementation.md) remains separate.
