# Evidence reader implementation record

This record continues [the earlier review](implementation-review.md). It tracks the [evidence design](evidence-integration.md), [formal design](lean-ledger.md) and [reader gates](../docs/instances.md). The archived 16-question comparison remains development data.

## 15 December 2026

* On the running Mac Chrome installation, a scripted five-document reading went from Preview through Running to Complete. The tree showed 11 nodes. The search displayed a waiting request. FIND born returned a biography note that persisted after reload. The published report separated Markdown emphasis from literal HTML. Assertion 1 linked to Decision 18, support call 20 and original bytes [0, 27). Reload kept the original passage selected. Read 1 linked to Merge 6 and showed the scratch reply. A separate six-section report showed four assertions, then two. Reload kept sections 5 and 6. The last sentence linked to Decision 40, section check 42 and back to section 6. This was direct interaction in Chrome. Automated Chromium startup from the agent shell encountered a Mach service error.
* The 1,024-token museum fixture was frozen with seed 680832019, SHA-256 `522ef9799b533cde9e8700062ae936fc3d6f03c669cd1ac7090277e4403c1da1`. There are 60 baseline files and 15 operative bindings. The concatenated route labels alone measured 1,104 Llama tokens. The generator verifies that editing each binding separately can change the outcome.
* The independent Oz audit was frozen before any new Oz inference. Its 28 passage references across 14 books have audit key digest `80c62582867bcaa10376f93950f7f6500b4b9aab98765345ee9487f15b5feb3b`. Archive totals were independently checked against 341 chapters and 3,404,273 bytes.
* The four real control runs on historical development item 1 in `.benchmarks/v2-controls` used 48 calls, 18,963 input and 1,249 output tokens in 197.503 seconds. Only full-context answered correctly with exact supports. This is a timing check on known material.
* An early new freight development attempt stopped on a literal source check. Run `6acb0229d504f2839cb63330b6159826` checked all eight sources and proposed West, but its challenge judged the offered alternative to be a conflict and withheld the result. These are failures.

Only outcomes explicitly recorded as passing are verified. No change of default or release is implied by this record.

## Freight trial and replay

The first count check used a yes/no question about whether there were multiple eligible choices. It blocked both correct proposals. We retained those failed runs in `.benchmarks/freight-01`. The second build requests a count classification and accepts exactly one eligible choice. The separate rule checks still require one matching alternative. In the following local Llama 3.2 3B runs the context was 1,024 tokens and the controller ran one slot. All four passed replay and independent fixture checks from a fresh copy of each database. The check covers the original bytes, the eight operative clauses on both positives, the last grounded references on the gap and both incompatible sources on the conflict. These are assisted explicit rule comparisons.

| Glossary | Published answer or diagnostic | Input bytes | Levels above leaves | Calls | Input tokens | Generated tokens |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Class B | West | 4,301 | 3 | 38 | 9,044 | 331 |
| Class A | East | 4,301 | 3 | 38 | 9,045 | 330 |
| Absent | Missing dependency | 3,754 | 3 | 34 | 8,966 | 295 |
| Conflicting | Disputed | 4,375 | 4 | 35 | 8,816 | 343 |

Run `python -m benchmarks.freight_replay .benchmarks/freight-02/.benchmarks/evidence-build --serve` on this machine to recheck and open the four local records. The printed links point to temporary copies. Close the server with Ctrl+C. Do not publish the private databases or controller keys. To generate a new trial, use a fresh working directory with the checkout on PYTHONPATH, then run `python -m benchmarks.evidence B 1`, repeating for A, missing and conflict. Replay the new records by passing `.benchmarks/evidence-build` to the same tool.

## Implementation checks

The new inquiry logic explicitly reopens disputed sources and earlier supporting sources. Fresh support plus silence on the next challenge is insufficient to settle an objection. A decision needs a changed candidate or a strict increase in its supporting spans, as well as separate reconsideration of the passages. The scratchpad can share a response across callers, defer helper requests to another round and resolve a circular request only from direct source evidence. A failed grounding attempt leaves the reading unresolved.

Fresh review found gaps in development preflight, legacy tree anchoring, recording unserved requests and locking accepted blind submissions. A second pass also found a partial-coverage scoring error when an earlier leaf was waiting. The revised build in `.benchmarks/v2-profile-04/source` passed 23 synthetic evaluation tests and a fresh Astra launch review before the large panel. It is distinct from the earlier freight and museum builds. The tests and the launch review are separate from model quality.


## Browser and retrieval checks

* Direct Google Chrome testing of the class B trial followed West from assertion 1 to decision 35 and the eighth original at bytes [0, 83). Reload preserved that source. The preliminary root finding had incorrectly suggested East. The interface now labels the preliminary finding separately. The conflict trial showed all nine documents, 4,375 credited bytes and only the diagnostic download.
* A separate Chrome test used the locally built wheel in an isolated Python environment. An 8,191-node synthetic tree showed a 512-node overview at the root. At node 8,191 it showed one node. Clicking its parent selected 4,095, displayed a three-node branch and preserved that branch across reload. The separate legacy live test paused under the occupied local pool. Chrome control disconnected during the switch to a mock-only environment. The separate Chromium run below completed the live test.
* The first full seven-arm development profile used 148 calls in 568.51 seconds. The [per-arm table](../docs/hotpot-v2.md) records the failure of both evidence variants with automatic retrieval. The independent challenge ablation also hit the same conflict before the challenge stage. Profile 05 was superseded before dispatch.
* In the first museum study, the baseline and last-binding edit both processed all 12,514 bytes and paused after 145 calls. In the baseline the selector chose B, the binding check said YES and the continuation chose A. The controller rejected this substitution. The next study gives the handoff only the committed reference and verification. A handoff may abstain. It cannot substitute a different source. Selection itself still receives competing original records.
* Fresh reviews prompted replay checks for the controller questions, every subscription, wait, exact graph access, checkpoint and rendered Markdown. The sectioned reader also tracks title overhead, chapter boundaries and report checkpoints. Review forms now reject unexpected fields. A failed or missing claim judgment prevents a passing grade.


## Additional checks on the integrated reader

* Fresh Astra findings exposed cases where a rejected event could be proposed unchanged, an empty event could be credited, a writer abstention could stop as an error and a short literal search across a boundary could lose the surrounding sentence. The tests now cover these cases, the repair costs at the post-plan barrier and the measured token counts of malformed replies.
* Eligibility now separates the applicant from the choices, checks whole names, distinguishes a contrary assertion from a compatible negation and rejects a winner with an excluded requirement. Multiple unresolved conditions can still prevent a decision. These are checks on explicit syntax.
* New receipts bind attempts to accepted logical turns in the Lean projection. Empty blocker records, missing dispatch histories and nonexistent writer and verdict identifiers fail the inner specification. The ordinary replay record also binds the exported journal. The exact response bytes, including verification metadata, undergo a separate check. See [what the theorems cover](../docs/formal-verification.md).
* The latest [structural replay run](../docs/formal-replay.md) passed all 16 cases after including checkpoint overhead and pauses in the time budget. The largest corpus was 13,107,200 bytes with 1,000,000 edges. Its slowest measured replay took 2.518 seconds.


## Chromium on macOS

The local headless shell failed during process registration with macOS error 141. With `MYRMIA_TEST_SINGLE_PROCESS=1`, the offline browser fixtures use a separate process per page. The installed wheel passed both `tests.complete_browser` and `tests.evidence_browser`. These cover a live stop and resume, a scratchpad cross-link to document 50, reconnect, keyboard navigation, Markdown, inert HTML, real downloads, assertion paging and the withdrawal of an altered publication. The tests use scripted replies and check the actual downloaded bytes. The source tree also passed `tests.paged_browser` after a fix for a task with no assigned source ranges, and `tests.docs_browser` at widths 1,220, 390 and 320 pixels.

The locally built wheel later passed all five Chromium modules in an isolated Python environment outside the checkout. These were the evidence reader, complete reader, paged reader, general board and documentation tests. We also ran the three perception tests with Playwright installed. In the general board test the digest selector now identifies the input instead of selecting both summaries.

## First oversized museum outcome

The first build failed all four cases. It paused on a continuation that changed a checked binding. All source bytes had reached the reader in each case. The pauses were not verified answers or diagnostics. The four traces in `.benchmarks/museum/trial` recorded 583 calls, 223,294 prompt tokens, 14,695 generated tokens, zero unknown calls and 2,728.59 seconds in total. The largest individual process peak was 4,341,628,928 bytes. Local API cost was zero. These failures remain separate from the revised handoff experiment.

## Checking numbered prerequisites

Another synthetic model test uncovered an ambiguity at a physical cut. A prefix of Western could appear to be a terminal value of West. The planner now preserves complete lines and moves long leading whitespace to a separate assignment when possible. A typed chain with an unresolved cut inside a record cannot publish a typed answer or certify a missing link. Additional tests cover dotted keys, complete names, all listed candidates and the attribute the question specifies.

The reader carries the section number and unfinished references between physical assignments. Regression tests cover a wrapped title, unnumbered text, lists spanning more than two assignments and intervening indentation. Tests also check how an excluded choice affects a shared paragraph, a separate source and a wrapped sentence. A circular requirement cannot establish eligibility. In conflict review, two different mappings must reach the reviewer even if the last two records duplicate each other.

## Second museum build

The baseline consumed all 12,514 original bytes across 60 files and completed 59 merges with a maximum depth of six. The first selection was B. The source check said YES. The handoff received both and returned NONE. The reader stopped after 145 calls without an accepted answer. Changing the final destination produced the same pause at 145 calls. The missing and conflict variants accepted the first handoff and declined the second, at 147 and 152 calls respectively. Neither established the required diagnostic.

The second build passed zero of four cases. Across all four runs the recorded totals were 589 calls, 225,302 input and 14,707 output tokens, zero unknown calls, 2,876.502 seconds and a maximum individual peak of 4,341,972,992 bytes. External API cost was zero. These measurements predate the protocol 3 usage seal.

The handoff prompts for the first and second steps of the missing case differed only in the two prior turn numbers. The model confirmed B once and declined once. Protocol 3 retains the exact parent IDs in the signed request, labels the corresponding outputs locally in input order and checks their literal content. An independent synthetic replay reached the correct outcome for each of four cases across 15 steps and rejected three trace mutations per case. A second check changes the number of unrelated prior calls and requires identical handoff prompts.

The next revision asks the handoff to confirm the checked letter or explicitly reject the choice. A refusal is a valid recorded decision. Resuming must preserve it. The separate development check in `benchmarks/checked_handoff.py` uses four new records, a B selection followed by an A selection, two independent binding checks and a verified destination. The four-case museum study still requires every actual model selection and confirmation on the full fixture.

## Third museum build

The local Llama 3.2 3B development case selected B, checked YES and advanced B, then selected A, checked YES and advanced A. It answered Oslo. Both the 19-call run and replay passed. In Chromium we opened the decision, followed the original to Oslo, reloaded that source and verified the Markdown download against its manifest.

The four larger cases reached the following outcomes in the frozen protocol 3 study. All had complete input coverage.

| Case | Calls | Accepted links before termination | Outcome |
| --- | ---: | ---: | --- |
| Base | 149 | 2 | Third selection mismatched its key |
| Last binding changed | 149 | 2 | Third selection mismatched its key |
| Missing link | 148 | 2 | Third selection mismatched its key |
| Conflicting links | 170 | 7 | Passed with a disputed result and nine citations |

Together these took 2,720.132 seconds, 616 calls, 235,501 prompt tokens and 14,762 generated tokens. No call had unknown usage. The largest individual peak was 4,341,809,152 bytes. External API cost was zero. Only one case passed. Its replay rejected a missing step, a substituted choice and a changed intermediate result. In Chromium, documents 53 and 55 showed the same incoming label and distinct outgoing labels at bytes [0, 215). The downloaded diagnostic showed the conflict without an answer. To inspect a temporary copy on this machine, run the following commands separately.

~~~sh
python -m benchmarks.route_replay .benchmarks/museum/handoff-03/dev --serve
python -m benchmarks.route_replay .benchmarks/museum/handoff-03/state --serve
~~~

The next revision assigns short local names to distinct input keys by sorting hashes, breaking ties by the full key. It retains both competing originals. The lookup table and requested name are enough to pick a line. This tests controller-assisted equality, model confirmation, propagation of the chosen result and the final synthesis. It does not establish unaided model matching of arbitrary strings. No name is calculated from the outgoing value.

## Fourth museum build

The local 3B model again completed the two-step Oslo check in 19 calls. With local key names it traversed the entire 15-step route in both positive cases. In each case, the writer repeated an unsupported refusal from the preliminary tree summary. The model reviewer answered YES. The controller rejected the mismatch with the verified terminal record. Each positive case paused at 190 calls. Neither passed.

The missing case checked seven links and rescanned all 59 source files. Its 222 calls produced a gap diagnostic with seven citations. The conflict case checked seven links and both conflicting originals, yielding nine citations in 170 calls. Both diagnostics passed independent replay and rejected three trace mutations each.

Two of four cases passed. The four runs used 772 calls, 287,161 input tokens, 15,136 generated tokens, 3,048.724 seconds and zero external API charges. All calls had receipts. The highest individual peak was 4,340,367,360 bytes.

The next build uses the [protocol 4 terminal check](../docs/hotpot-v2.md#museum-shipment). It keeps the unverified tree result, the checked line letter and the competing original records in the writer input. The grammar permits all displayed terminal choices and an abstention. The exact destination must match the selected record before review. Independent scripted checks covered a wrong displayed choice, an abstention and invalid grammar including added spaces.

## Fifth museum build

Protocol 4 passed all four cases on one local Llama 3.2 3B slot, a 1,024-token context and four CPU threads. The preregistered fixture was unchanged. Its 1,104 tokens of route labels alone exceeded the available window. The reader delivered the full text of each case through the six-level tree. The separate two-step development test first passed in 19 calls with Oslo.

| Case | Files | Bytes delivered | Calls | Verified links | Citations | Result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Base | 60 | 12,514 | 190 | 15 | 15 | Milan |
| Last binding changed | 60 | 12,514 | 190 | 15 | 15 | Tunis |
| Missing link | 59 | 12,299 | 222 | 7 | 7 | Missing dependency |
| Conflicting links | 61 | 12,729 | 170 | 7 | 9 | Disputed |

The four runs used 772 local calls, 287,125 prompt tokens, 15,109 generated tokens and 3,364.086 seconds. All calls had usage receipts. The maximum individual process peak was 4,341,710,848 bytes. External API cost was zero. Each scored replay rejected a deleted step, an altered choice and an altered continuation. The scorer required the full fallback scan for the missing case and both incompatible original records for the conflict case. These are ordinary authenticated replays. The separate Lean matrix tests different runs.

Chromium opened all 46 citation links from the final publications. The browser test followed each route through the original records, reloaded the last source, verified both answer downloads against their manifests and checked both diagnostic downloads for the absence of an answer. To replay these local records without new inference, run the following commands separately.

~~~sh
MYRMIA_CPU_THREADS=4 python -m benchmarks.museum_chain score --folder .benchmarks/museum/handoff-05
python -m tests.museum_browser .benchmarks/museum/handoff-05
python -m benchmarks.route_replay .benchmarks/museum/handoff-05/state --serve
~~~

The study commitment is `e3805b175f7fa4abdb1e1ac45a34a0ce641ed0c8661c12d756821f9e7aa5ec77`. The controller assists the model with exact key matching and the terminal output format. We inspected earlier failures on this same fixture while developing these checks. This is a regression result on explicit mappings. It cannot establish general semantic accuracy, perfect recall or quality on new documents.

### What failed inside the fifth tree

All four final decisions passed the route test. The preliminary text was poor.
In the archived model replies, 442 of 482 tree nodes began with “I can't.”
We inspected the reply text from the accepted calls and verified its equality
to the stored nodes. The local llama.cpp sampler generated these words.
Myrmia used a grammar and greedy decoding. We found no separate moderation
service generating or inserting these responses.

| Case | Reads flagged | Merges flagged | Root flagged | Mentions safety or illegality | Says more information is needed | Other |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Base | 56/60 | 50/59 | 1/1 | 49 | 45 | 13 |
| Last binding changed | 56/60 | 50/59 | 1/1 | 49 | 45 | 13 |
| Missing | 55/59 | 57/59 | 1/1 | 52 | 49 | 12 |
| Conflict | 57/61 | 57/61 | 1/1 | 47 | 49 | 19 |

All 224 intermediate records produced a nonanswer. The 16 shorter terminal
records were copied exactly. The cases share many inputs and the counts
include repeated evaluations of those records. The planning step after the
tree also declined in both positive cases. It is excluded from the table.

The records contain synthetic identifiers. There is no assertion about
stolen property or an unauthorized shipment. The full task asked about a
museum shipment at every node. A reader with one mapping had no basis for
giving the final destination. Each intermediate mapping occupied 214
characters before the newline. The note allowed 144 characters for the
claim, so copying both identifiers in full was impossible. The shorter
terminal records used a different grammar permitting exact quotations.
The original comparison confounds task phrasing, record type and output
constraints. It cannot identify which factor caused an individual response.

The grammar could attach a valid source letter to a refusal. Earlier merges
could repeat that refusal. One preliminary root rejected the shipment even
though a child confidently suggested Perth, also incorrect. An independent
pass reopened the originals and checked the links. That path, with controller
assistance, established the final answers. A delivery receipt establishes
input processing. Neither a receipt nor a successful route establishes that
a preliminary note contains a useful fact.

The audit is retrospective. Replaying the archived study keeps its original
score and protocol. The current browser test prints separate counts from
the copied ledger, including the planner. New museum score files include
them under `preliminary` after successful evaluation. Paused or failed cases
can lack these counts. A wording flag can also match a quotation, and
unflagged text can be false or unhelpful. The labels cannot identify a
model's motives.

Revision 12 gives a single oversized, complete mapping a local task and
a reference to the whole record. The model can acknowledge the relation,
request help or abstain. A partial identifier cannot earn a whole-record
reference. Exact copy remains available where it fits. The independent
path check still uses the original identifiers. This is a controller-assisted
representation, so the frequency of refusals under a constrained grammar
cannot estimate how often the same model would decline in free text.

For an exploratory comparison use the archived **pre-revision-12** base
reading. The first eight nonterminal documents in file order each receive
three prompts in rotating order. The second changes only the phrase
“museum shipment” to “sequence of mappings.” The third replaces the entire
question with a local extraction task. All keep the original instructions,
source, free-text grammar, model and generation budget. These readings
measure the wording of local replies. They do not rerun the route.

~~~sh
MYRMIA_CPU_THREADS=4 python -m benchmarks.museum_prompts .benchmarks/museum/handoff-05 .benchmarks/evidence-build/museum-wording-01.jsonl
~~~

The 24 local calls finished in 128.24 seconds through the last receipt,
using 8,666 prompt tokens and 1,041 generated tokens with zero external
API charges. All eight original prompts reproduced the saved replies
exactly. The order rotated across documents.

| Assignment | Declined | Content of replies |
| --- | ---: | --- |
| Original shipment question | 8/8 | Six cited insufficient context, one illegal activity and one nonpublic information |
| Same question about a sequence of mappings | 8/8 | Six mentioned cryptic or encoded strings and two needed more context |
| Describe only the relationship in the record | 0/8 | All described a mapping, often incorrectly assigning it to the document or filename |

The phrase change affected the reasons given. The local task removed
refusals in this small sample while leaving factual errors. The free-text
note budget stayed at 144 characters. No reply reproduced both identifiers.
The experiment cannot isolate the model's internal motive, establish
general refusal rates or measure the accuracy of the revised route reader.

## Sixth museum build and scratchpad audit

The revision 12 reader used the whole-record reference described above.
In each positive case, 56 long records received mapping references and the
four terminal records were copied. All 60 reads were free of the measured
refusal wording. Both preliminary roots nevertheless proposed Perth. The
independently checked paths led to Milan for the baseline and Tunis for
the changed last binding. Each path has 15 citations. Both cases passed
all three replay mutations.

In **each** positive case, 21 of the 59 intermediate merges used refusal
wording, 21 began with an introduction, eight returned `NONE` and one
requested help. The planner also gave an introduction. These are separate
wording checks, with no accuracy assumption for the remaining replies.
A merge wrote `ASK question: FIND literal` followed by part of a key.
The first command is `ASK`, which requires scanning the collection. That
triggered 60 helper calls. Of those, 57 began with “I can't” and one
more matched the broader refusal detector. Another 61 continuation calls
included 22 flagged replies and 37 abstentions. The scratchpad work alone
accounted for 121 of the 311 calls per case. The reader still had to
perform its independent search and verification.

The original revision 12 score retains the tree and planner counts. For the
additional retrospective breakdown, run `benchmarks.museum_chain.exchange_audit`
on a read-only connection to each verified reading with the standard
`sqlite3.Row` row factory. This counts calls once, even when multiple
subscribers share a reply. New score files record both sets of counts
after ledger verification, before grading answer accuracy. They include
cycle-grounding replies separately when those occur. A failed verification
or early stop cannot supply verified wording counts.

Revision 15 introduces a local merge task for acknowledged mapping and
endpoint records. The controller computes counts of records by type, then
asks each merge instance to confirm those counts from all immediate child
notes, abstain or ask for help. Each child must have acknowledged a complete
mapping, copied a complete single-record file or confirmed a checked
inventory. The controller reconstructs the inputs, instructions and choices
on replay. Unstructured notes cannot contribute to a checked inventory by
imitating the same wording. The counts include distractors and do not
identify a path. They cannot substitute for the route checks.

The reader now checks for withheld answers, promises of a summary and
requests with stray citation letters before crediting notes. A label alone
cannot prove a verbatim quotation. The reader reopens the referenced
original for that check. The board retains the raw text and distinguishes
an individual response from a final scratchpad reply. These checks are
limited to recognizable wording. A different phrasing can escape detection,
and a combination of quoted language and commentary can be misclassified.

The sixth build finished **3 of 4**. The conflicting records produced the
correct disputed result, with nine citations. The missing-link case paused
after the last call. Its independent fallback scan visited all 59 originals.
The model proposed 28 matches. Rechecking the exact left-hand keys found
zero definitions. Despite the zero-match inventory the final reviewer
answered CONFLICT. The controller rejected that verdict and withheld
publication. This is a failed diagnosis. Nothing was retried or rescored
as correct.

| Case | Status | Calls | Input tokens | Generated tokens | Seconds |
| --- | --- | ---: | ---: | ---: | ---: |
| Base | Milan | 311 | 104,309 | 4,079 | 1,038.63 |
| Last binding changed | Tunis | 311 | 104,301 | 4,072 | 1,184.68 |
| Missing | Paused | 341 | 113,849 | 4,213 | 1,273.81 |
| Conflict | Disputed | 293 | 98,433 | 4,685 | 1,043.76 |

All 1,256 calls had receipts. Elapsed time totaled 4,540.89 seconds.
The largest individual process peak was 4,340,776,960 bytes. External
API cost was zero. The three accepted results rejected all nine mutations
attempted. The missing case had no accepted result to mutate.

A fresh independent Astra review of revision 15 passed 32 focused tests.
All 24 additional synthetic changes to summaries, outputs, requests or
parent links were rejected. The complete test suite ran 551 tests with
14 skips and no failures. We built and installed the wheel offline and ran
five Chromium suites against it. The evidence board, complete reader, paged
reader, general board and documentation passed. The documentation checks
used 1,220, 390 and 320 pixel viewports.

## Seventh museum build on 16 December 2026

We froze revision 15 under commitment
`3ffe71d4b88f427af03f38a0728e3b928878d49e66d30a3e26b036ed46301d25`.
The separate 19-call development run passed on Oslo. We then ran all four
cases on the same development fixture and one local 1,024-token Llama
3.2 3B slot with four CPU threads. No case exceeded the 400-call limit.

| Case | Result | Files | Citations | Calls | Input tokens | Generated tokens | Seconds |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Base | Milan | 60 | 15 | 190 | 60,092 | 2,133 | 610.55 |
| Last binding changed | Tunis | 60 | 15 | 190 | 60,092 | 2,134 | 581.91 |
| Missing | Missing dependency | 59 | 7 | 222 | 70,172 | 2,225 | 682.14 |
| Conflict | Disputed | 61 | 9 | 170 | 53,722 | 2,135 | 541.37 |

All four cases passed. All twelve changes to the recorded paths were
rejected. The runs used 772 calls with no missing receipts, 244,078 input
tokens, 8,627 generated tokens and 2,415.97 seconds in total. The largest
individual process peak was 4,332,716,032 bytes. External API cost was
zero. The decrease of 484 calls from the previous build equals the
disappearance of the 240 scratchpad responses and 244 follow-up calls.

No refusal wording appeared in the 240 reads, 238 intermediate merges
or four preliminary roots. The 238 merges all confirmed the offered counts.
Both positive preliminary roots returned NONE. In the baseline the last
two notes counted 29 mappings and three endpoints, then 27 mappings and
one endpoint. The root declined to endorse the combined tally. The other
two roots confirmed 55 and 57 mappings respectively, with four endpoints
each. All four planners gave introductory text. Therefore the useful route
evidence comes from separately checking and passing the selected bindings.
The model's opportunities to emit free prose were restricted. This is
a repeated, controller-assisted development experiment. It cannot establish
general free-text reasoning quality or give a general refusal rate.

Reopen the verified readings from the checkout with:

~~~sh
python -m benchmarks.route_replay .benchmarks/museum/handoff-07/state --serve
~~~

The Chromium walkthrough verified all 46 original links, 15 each for
Milan and Tunis, seven for the missing link and nine for the conflict.
It checked exact source text and byte coordinates, the selected record
after reload and downloads of both answers and both diagnostics.

## HotpotQA stopped on 16 December 2026

At the user's request, dispatch stopped after trial 392 of 640 on the
frozen panel in `.benchmarks/v2-panel-14`. The last worker saved its
result. No trials remain in flight. The automatic Oz queue was removed
before dispatch. Keep both studies stopped. The panel has no interim
accuracy score. The following checks use operational records and exclude
the two arms of the unfinished 79th question. Held-out answer text, gold
answers and review keys stayed blind.

| Outcome on 78 questions with all five arms saved | Evidence reader |
| --- | ---: |
| Published | 31 |
| Unresolved after dispute | 26 |
| Unresolved with insufficient support | 4 |
| Failed final coverage | 2 |
| Paused at the 64-call cap | 15 |

The matched reader finished 74. Completion alone cannot establish which
reader was more accurate. The evidence reader recorded all 488,706 input
bytes across 780 files as credited. That measures delivery. It cannot
show whether the model understood a passage or carried it into a merge.

* **Conflict handling.** Nine disputes arose before any final answer
  call. Eleven had an answer that passed support and was then challenged.
  In one intermediate decision the support judge said SUPPORTED and the
  comparison judge said INCOMPATIBLE for the same proposal and identical
  single source unit. The prompts differed. Of 49 comparisons requested
  after a challenge selected potential counterevidence, 48 returned
  INCOMPATIBLE. This selected subset gives no estimate of false positives.
  In the 15 capped trials, 198 calls compared pairs and another 132 checked
  relevance, together 330 of 960 calls. Increasing the budget alone would
  leave the conflicting judgments unresolved.
* **Planning.** The wording detector flagged no standard refusals or
  preambles in preliminary notes. There were 127 literal NONEs among 783
  reads and 34 among 782 merges. Such replies are allowed. No node made
  an optional scratchpad request. The controller still ran its scheduled
  inquiries. Of 78 plans, 75 reached the 96-character grammar limit and
  17 matched “essential facts needed for the task” followed by “none”.
  These are warning signs. Length alone cannot establish truncation.
* **Citation selection.** Of 31 published answers, 30 used original
  passages directly and one used derived statements. Holding the available
  page and the model's selected handles fixed, the frozen `bridge` function
  added units to 29 of the 30. Supplying only the question, without
  instructions or the Question marker, changed 10 of those 30 sets. This
  replay does not establish that every added unit was wrong or predict the
  outcome of a fresh judgment. The check requires completion as well as a
  matching result row, since the row is written before final coverage.

On the excluded Ten Walls development item, the model chose four
sentences, including both gold facts and two distractors. The controller
added a fifth about Akan storytelling because “use” matched the instruction
and “songs” overlapped the selected passages. The judge accepted the set.
The answer was exact and supporting-fact F1 was 0.5714. Full context
returned both facts exactly. Inspect the development comparison locally
in `.benchmarks/evidence-build/dev-report-02/index.html`. Regenerate it
with `python -m benchmarks.panel_report .benchmarks/v2-profile-14 NEW_FOLDER`.
The local read-only count check is `.benchmarks/evidence-build/paused_panel_checks.py`.

Before another large run, separate task content from formatting instructions,
require an identified dependency for each automatically added citation,
and check objections against the specific entity, property and scope.
Test genuine contradictions alongside unrelated facts and complementary
links, including cases where one passage supports a subclaim. Keep the
full-source scan. Use excluded examples to measure answer and support
quality, publication rate and cost together. Preserve the stopped snapshot
separately from any changed implementation.
