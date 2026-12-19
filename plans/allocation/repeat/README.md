# Did the corrections improve delivery?

**Both builds delivered 0 of 8 Client results. Neither produced a reviewable board draft in four attempts.** Default and fixed each delivered 0/4 on the Client and 0/2 drafts on the board, per build. In the primary cells, no wrong answer was published and no user received code, a patch, an answer, or a clarification question. The [Stage 1 delivery test](../../planning-and-resources.md#5-show-what-happened-and-measure-the-change) remains open.

**Start with [the research question](claim.html#top).** Read the original prompt, then choose [candidate 08](claim.html#candidate-main-08). Myrmia sent nine passage assignments covering both papers. All nine timed out. Open a reader in the task index and follow its send to see the actual question, source bytes and instructions. The [reference](claim.html#reference-main-08) stopped at a partial plan. The [earlier split](../claim.html#extra-35b-claim) recorded no reader sends.

[Observation data](observations.json) · [Source materials](../../stage-0/README.md#what-the-evaluator-supplied) · [Earlier comparison](../README.md) · [Evaluation plan](../../planning-and-resources.md)

## First outcomes

The links open individual attempts on reference `403151b` and corrected candidate `f66f22e`. The times include setup inside each observer. Startup means the default Gemma service failed to initialize Metal. Draft limit means a response stopped at 1,800 output tokens. Review limit means the checker stopped at 1,024. These are distinct from the ten-minute deadline.

| Cell | Request | Interface | Selection | Reference · s | Corrected · s |
| --- | --- | --- | --- | --- | --- |
| 01 | Figure 8 | Client | Default | [Startup · 29.91](figure.html#reference-main-01) | [Startup · 28.55](figure.html#candidate-main-01) |
| 02 | Figure 8 | Client | Fixed | [Draft limit · 112.73](figure.html#reference-main-02) | [Draft limit · 123.01](figure.html#candidate-main-02) |
| 03 | Figure 8 | Board | Default | [Startup · 25.66](figure.html#reference-main-03) | [Startup · 26.41](figure.html#candidate-main-03) |
| 04 | Figure 8 | Board | Fixed | [Draft limit · 109.62](figure.html#reference-main-04) | [Draft limit · 113.92](figure.html#candidate-main-04) |
| 05 | Alignment | Client | Default | [Startup · 20.80](app.html#reference-main-05) | [No edit route · 0.31](app.html#candidate-main-05) |
| 06 | Alignment | Client | Fixed | [Deadline · 600.29](app.html#reference-main-06) | [No edit route · 0.25](app.html#candidate-main-06) |
| 07 | Research | Client | Default | [Section too small · 0.26](claim.html#reference-main-07) | [127 calls required · 0.26](claim.html#candidate-main-07) |
| 08 | Research | Client | Fixed | [Draft limit · 102.32](claim.html#reference-main-08) | [9 reader timeouts · 397.28](claim.html#candidate-main-08) |
| 09 | Tram | Client | Default | [Startup · 23.32](tram.html#reference-main-09) | [Startup · 23.18](tram.html#candidate-main-09) |
| 10 | Tram | Client | Fixed | [Draft limit · 88.25](tram.html#reference-main-10) | [Review limit · 98.24](tram.html#candidate-main-10) |
| 11 | Tram | Board | Default | [Startup · 23.91](tram.html#reference-main-11) | [Startup · 23.54](tram.html#candidate-main-11) |
| 12 | Tram | Board | Fixed | [Draft limit · 81.53](tram.html#reference-main-12) | [Draft limit · 93.29](tram.html#candidate-main-12) |

### What happened inside

* **Figure 8.** The paper was indexed as binary. Fixed requests showed all 34 file names and 865 sample bytes across 20 files, with no notebook body or figure. Default reference requests indicated a count of 34 files without a listing. Corrected default requests contained seven names and 40 sample bytes. All four default Figure calls failed at startup. The corrected Client classified the requested output as reviewed text. Its planner recognized the five-sample problem and unverified assets but ended mid-sentence. No code or verified location was supplied, so the four training counts and uncertainty bands could not be tested.
* **Alignment controls.** The [reference planner](app.html#reference-main-06) asked for a change plan. The root retained the original request as a check, but the children worked on analysis, documentation and test advice. Myrmia sent three solves concurrently at 92.76 seconds. The service launched them sequentially on its one slot. It logged 12 launches across 13 application sends in this case. Seven workspace operations missed the actual panel render. The test worker had a listing ending before the test file and was told to finish. Two notes survived. One checker returned empty text at its limit. Two other calls timed out. The [corrected build](app.html#candidate-main-06) said before inference that the text route could not change the project. Neither produced a patch for the placement tests.
* **Research.** The evaluator supplied both papers, including the published challenge. Independent literature search was outside this case. On default, the corrected estimate stopped counting the question twice for section sizing. The 4,096 fallback window left 1,690 bytes per section. The estimate required 63 reads, 62 merges, writing and review, against 16 calls. On fixed, the optional draft timed out after about 37 seconds. The harness created 14 tasks and sent eight overlapping passages of the article plus the full response paper. Adjacent article passages overlap by 512 bytes. The nine prompts covered all 90,559 source bytes. Each included the question twice, once as context and once as the owner's goal. The second copy trimmed trailing whitespace. The summary instruction allowed 80 words and 1,152 bytes. The prompts described data commands even when they warned the reader it had no spare calls. After waiting for the single slot, reader timeouts ranged from 18.2 to 50.1 seconds. No reader replied. Four merges, writing and checking could not proceed. Six calls and about 203 seconds remained. The error mentioned the earlier planning timeout. Model identity is unconfirmed on this attempt.
* **Tram.** The [corrected Client](tram.html#candidate-main-10) skipped drafting and sent the complete question and two files to the writer and reviewer. The writer used four directed rides and excluded walking. Pooling labels 6 and 7 adds Canal. The answer treated the labels as immaterial. The files give no definition. If they represent editions, 7 reaches Abbey, Museum and Park, and 6 has no departure from Quay. The writer gave neither qualification. The checker had both files and a prompt to check assumptions. It returned no visible verdict at its output limit. The caller got an exception. The default route stopped after a single startup failure.

## Separate diagnostics

One of the corrected diagnostic calls returned a file. The other two produced drafts. None replaces a primary observation.

| Case | Reference | Corrected |
| --- | --- | --- |
| Figure board | [Empty response at draft limit · 85.30 s](figure.html#reference-more-04) | [Editable draft · 74.89 s](figure.html#candidate-more-04) |
| Tram Client | [Review limit · 175.13 s](tram.html#reference-more-10) | [Repaired and published · 226.28 s](tram.html#candidate-more-10) |
| Tram board | [Draft limit · 80.84 s](tram.html#reference-more-12) | [Editable draft · 66.19 s](tram.html#candidate-more-12) |

**[Watch the repair](tram.html#candidate-more-10-index).** The checker caught Quay in the four-ride set. The loop returns to Quay at ride three and leaves again on ride four. The checker also claimed Quay recurs at five, an error the writer avoided in its repair. The repair prompt included the full candidate and 1,000 of 1,029 feedback characters, ending mid-word. The revision removed Quay and correctly said the next return comes at six. The checker then passed the revision. The published 1,538-byte file matched the returned text, including when reopened by a new Client on a copy of the captured state. It gives the pooled and line-7 results and discusses the ambiguous number. It never considers edition 6 having no departure. That is partial credit under the frozen criteria. In the reference diagnostic the assignment lost the planner’s request to state a route assumption. The worker silently pooled both labels and contradicted its own table about odd rides. A partial PASS at the output limit yielded a failure.

**Draft quality.** The corrected Figure draft flags the unread paper and asks for a runnable five-sample case. The harness logged an unresolved binary input and no minimum cost, but the board displayed “Max calls · min 3”. The draft assumes the notebook creates the images without opening it, and its PNG range includes other file types. The tram draft preserves the edges but confuses an exact-length journey with a shortest path. Museum and Park can each be reached in one ride and again in four. Both forms kept the eight-call ceiling. No human approved either draft.

## Qwen4-35B only

* [Figure 8 · 83.13 s](figure.html#candidate-strict-02) stopped inside the planner response at 1,800 tokens. It never created a Run.
* [Four tram rides · 99.44 s](tram.html#candidate-strict-10) went directly to one writer and its checker. The writer explicitly treated 6 and 7 as metadata, pointed out the uncertainty about Canal and omitted edition-specific results. The checker began with PASS but hit 1,024 tokens. The caller received an exception.

All three replies matched the required model ID. Neither attempt split. The plan therefore called for a separate project that naturally split.

**[Strict research follow-up · 412.05 s](claim.html#extra-35b-claim).** We used the unchanged question and XML from 08, the first corrected case observed to split. Myrmia generated the assignments. The planner and all nine readers timed out. The full question and the corresponding original passage were present in every reader request. Their individual time allowances after queueing ranged from 10.64 to 61.91 seconds. The harness continued sending the remaining passages after the first failure. No text reached a merge, writer or reviewer. About 188 seconds and six calls remained. Ten recorded local service launches support dispatch. **No reply confirmed the served model.** This demonstrates the requested routing and the recorded prompts. It cannot demonstrate a verified Qwen-only answer or what the model understood.

The follow-up used the same corrected build, one fresh CPU server with the settings below, a ten-minute call window, five setup minutes, 1 GB storage, two readers allowed 20 minutes each and $0 external inference. Its time covers the public call, excluding setup and subsequent inspection. The follow-up and the six diagnostic starts are outside the primary comparison, as are strict 02 and 10.

## Resources and limits

| Group | Seconds | Sends / replies | Input / output tokens | Cached input | Queue / service s | CPU prompt / generation s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Reference primary | 1,218.62 | 23 / 16 | 23,715 / 16,697 | 9,191 | Unavailable | 225.30 / 788.65 |
| Corrected primary | 928.25 | 19 / 5 | 6,114 / 7,105 | 239 | 71.83 / 845.03 | 89.62 / 334.67 |
| Reference diagnostics | 341.27 | 5 / 5 | 4,551 / 6,981 | 2,555 | Unavailable | 27.49 / 310.48 |
| Corrected diagnostics | 367.35 | 6 / 6 | 7,109 / 6,977 | 3,285 | <0.01 / 364.01 | 52.99 / 310.87 |
| Strict 02 and 10 | 182.57 | 3 / 3 | 3,705 / 3,725 | 2,602 | <0.01 / 181.98 | 15.12 / 166.78 |
| Strict follow-up | 412.05 | 10 / 0 | Unknown | Unknown | 123.70 / 287.95 | Unknown |

The 32 scheduled observations took 3,038.06 observer seconds, about 51 minutes, plus setup and review. External inference charges were $0. Service includes failed waits. Usage and cache counts cover replies only. The CPU columns sum complete prompt and generation timing pairs from the dedicated service, excluding canceled operations without those totals. These clocks overlap. The service reported model readiness at 29.54 and 30.27 seconds after startup. Server task IDs belong to the service and differ from Myrmia task IDs.

The reference sent 11 drafts, 10 solves and two checks in primary cells. The corrected build sent seven drafts, 11 solves including nine readers, and one check. A canceled reference coding operation logged at least 1,636 generated tokens outside the reply counts. Corrected research 08 alone used 71.82 seconds of queue time and 324.91 seconds in service with zero replies. Neither the observed time difference nor the reply totals measure compute saved. Tool and storage time, peak memory, energy, default service load and total generation across interrupted requests are unknown.

## How to inspect or repeat this comparison

1. Each page starts with the original user prompt. Choose an attempt and expand the received goal, file manifest, call index and timeline. The board section shows recorded text and selection fields after Draft. Filter the timeline or follow a send to its messages, result or error. A recorded task without a send has no recorded worker prompt. The draft, an unpublished version and the first outcome are different records. Commentary is optional and was added after the stop. Per-attempt downloads contain the observation summary and digests. Full application messages are in the HTML.
2. Use the [frozen cases and checks](../../stage-0/README.md#what-the-evaluator-supplied). See [the prior protocol](../README.md#reproducing-the-comparison) for the selection conditions. We compared clean Python 3.12.11 installations of `403151b6984e229b19c7ec49ba44b6daef9ca8f7` then `f66f22e08318b13cd01cb1d4c91c5e1514a8df6b`. The three active observer programs matched the earlier study. The candidate strict observer added only `sole_model=True`. For each build we ran cells 01–12, then diagnostic copies of 04, 10 and 12. The candidate strict attempts followed. Fresh state per start. The 32 starts allowed 320 minutes plus 60 minutes overhead, 15 GB and two readers budgeted at five minutes per record each.
3. For Client.ask use the original prompt and project folder for nested inputs or files for flat text, with 16 calls and ten minutes. In Chromium, register a worker, attach the folder or files and click Draft once with eight calls and ten minutes. Stop at the first response. The observer supplied no approval, extra guidance, feedback, retries or manual repairs. Original attachment bytes matched in every submission. The Figure board changed CRLF to LF. No rubric went to a worker. The browser's HTTP 400 during draft failure wrapped the underlying issue.
4. The host was an Apple M2 Max with 96 GiB unified memory. Default Client used local discovery. Default board registered the first eligible local Ollama model. Both selected Gemma 4 31B. The default service was left as found. Fixed used the only worker on `http://127.0.0.1:18543/v1` with OpenJev off. Ollama's bundled llama-server ran on CPU with four threads, one slot, 32,768 context, no warm-up and a fresh process per build. Cache could persist within each build. No competing experiment was sent to that server. Local analysis and review overlapped inference. Host load varied. All reported identities matched selection. The fixed label and GGUF metadata indicate Qwen4-35B-A3B Q4_K_M. The server reports 56,376,690,560 parameters. Weight provenance and the parameter count remain unverified. Only explicitly marked attempts enforced one model across roles.
5. At least two independent readers per observation checked first outcomes, recorded prompts, replies, assignments, tools and intermediate results against the frozen requests and rubrics. One additional diagnostic reviewer saw primary outcome summaries. Two others graded the five corrected diagnostic and strict records independently without that exposure. The pages omit private provider internals and replace the model directory with the file name and local project path with `input`. Payload digests cover the displayed JSON rendering. The raw states, frozen sources, screenshots and service logs stay local. The JSON records build and observer hashes, exact request digests, calls, measured usage and server timings where available.

These exposed examples are development evidence. Owner effort and acceptance are unknown. A successful alternative schedule under the same limits has not been demonstrated. Nothing here establishes an avoidable refusal, a causal scheduling effect, a model-size effect or a published benchmark score. [Disjoint evaluation and controls](../../practical-implementation.md) remain separate.
