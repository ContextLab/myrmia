# Family Photo Day

Can Qwen turn a packet of changing instructions into a usable handoff? The [volunteer request](prompt.txt) and [18 dated records](paper.txt) came from an independent author. This is a new development example. The [grading key](key.md) and [protocol](plan.md) were reviewed before the run. Neither goes into a model prompt.

## Live outcome

**Neither Myrmia caller got a handoff.** Direct Qwen returned one, earning 9.5 out of 13 from each blind reader. No route met the [acceptance criteria](plan.md). The new planner input worked on this request. Planning took one call in each Myrmia run. The remaining failures arose during summary revision and verification.

| Route | Calls used | Calls left | Seconds | Input tokens | Cached input | Generated tokens | What the caller got |
|---|---:|---:|---:|---:|---:|---:|---|
| A · ordinary | 14 | 2 | 65.601 | 26,937 | 11,607 | 3,314 | PromptError during verification |
| D · direct | 1 | 0 | 9.773 | 3,658 | 16 | 316 | A partial handoff |
| P · shared pool | 7 | 9 | 52.992 | 14,967 | 754 | 2,574 | PromptError during summary revision |

[Results](results.json) · [Review A](review-a.json) · [Review B](review-b.json). The letters on the review files identify readers. Both reviewed only the direct reply, without its route label. Model preload took 5.596 seconds separately. Direct had a one-call limit. Cached input is included in input. The service did not report separate reasoning counts. There were no inference charges. Neither Myrmia run exhausted its 600 seconds or 16 calls. All three observations closed at revision `aa5637e`. No operator intervened.

### Where to look in the walkthrough

Use `.benchmarks/photo-day/walkthrough.html`. The fragments below open the relevant screens. The browser checks covered all 22 sends, responses and changes and the single answer download at 390 and 1280 pixels wide.

* **Start at A, call 1** (`#0-A/1/inputs`). Both first planners saw the verbatim question and all 15,992 source bytes, including the late corrections, in a 16,247-byte inventory. Both returned a plan with no subtasks. Myrmia created two section readers and one merge automatically. The first section included the printed card. The second included WB-16, VC-17 and RS-18. The reader prompts label bytes from one (1–11,841 and 11,330–15,992). The viewer labels offsets from zero (0–11,840 and 11,329–15,991). All Myrmia calls contained the original question. Neither run tested a last-call planning reminder or a planner-created split.
* **A, calls 2–11** (`#0-A/2/response`). The two readers and then the merger each returned a bare list command. Two later repairs returned bare note commands. Myrmia rejected those five objects as summaries and asked for plain text. No list operation or scratchpad write ran on those turns. The first two merge summaries took 1,160 and 1,322 bytes. The third fit at 1,105. Call 3 saved the old upstairs Map Room and 9:30 start. Call 5 supplied the Garden Room and 9:15 update. The accepted merge on call 11 kept the correction but grouped check-in instructions with the yellow card.
* **A, calls 12–14** (`#0-A/12/response`). The writer and both verification calls received that merge and the same 29 original excerpts. They included the yellow card and later corrections, but omitted the reservation lookup procedure in RS-05 on line 47. The verifier also received the writer’s draft. The writer told volunteers to mark arrivals on the yellow card. RS-05 describes marking a reservation as arrived. CO-04 is a publicity card. That instruction was unsupported. The draft never reached the caller. At call 13 the verifier sent `MYRMIA {"list":0}`. Myrmia returned a file listing without contents. Call 14 returned `{"read":0,"offset":0}` without the command prefix. No read ran. The verifier produced no usable verdict, which blocked the root. This is distinct from detecting an error in the draft.
* **P, calls 2–7** (`#0-P/5/inputs`). The first reader went from 1,171 to 935 bytes after a repair. The second supplied 779 bytes. The first reader retained the old location and report time. The second supplied the revisions. The merger used the revised room and time on call 5. The merger was asked for at most 80 words and 1,152 UTF-8 bytes. It produced 1,564, 1,409 and 1,565 bytes. The two repair prompts differed only in the estimated spare calls. Neither included the rejected summary or its measured overage. The two-repair limit stopped the merge before the writer. There were no workspace operations or scratchpad writes. Extra pooled calls did not change the repair limit.
* **D, call 1** (`#0-D/1/response`). The direct model saw the question and file inline. Both reviewers counted 172 words excluding references. Both gave half credit on reservations, walk-ins, originals, email and USB delivery, and one of two citation points. Neither accepted the answer. They disagreed on whether its USB wording made an unsupported promise. IT-13 limits the option to households without email and promises a readiness call within ten business days.

The most informative next tests are whether targeted feedback can make a summary fit on its next revision and whether a verifier can recover from an incomplete command without approving an unsupported answer. Retain the failed drafts only as diagnostic evidence. Keep the real runs and scores fixed. This comparison cannot establish how often the changes will work or which budget mode is better.

## Follow the request

Open `.benchmarks/photo-day/walkthrough.html` locally after replay. Select a route, then start with the original request. **Inputs** shows the actual messages, source and available operations. **Response** shows what the model returned. **Changes** separates actions affecting shared storage, other nodes, artifacts, records and other activity before the next call. Use **What happened next** to continue. The final screen shows what reached the caller. Only closed, verified assignments appear. The private recording stays out of the published package.

## Check the comparison

A is an ordinary Myrmia request, D sends the prompt and packet directly, and P shares spare calls among agents. Both Myrmia requests use the public client with automatic planning. The only model is local Qwen4 35B. Direct input framing and deadlines differ, calls run in a fixed order and repeated text may be cached. This one example cannot establish a general benefit.

From the repository root with Python 3.12, run these offline checks. Browser tests require Playwright and Chromium.

```sh
python -m unittest tests.test_photo_day tests.test_festival tests.test_planner_inputs
python -m tests.capacity_browser photo-scripted
```

The following commands require the private recordings. The browser check also requires Playwright and Chromium. Report rebuilds the walkthrough if at least one route closed and verifies the copy used for independent reviews. Score also checks the published reviews against that copy.

```sh
python -m benchmarks.long_papers.photo_day report
python -m benchmarks.long_papers.photo_day score
python -m tests.capacity_browser photo-day
```

Two independent reviewers assess each distinct eligible answer without seeing the route. Each review file records `packet`, the SHA-256 of the exact blind packet, and `decisions`, keyed by SHA-256 of the answer text. Each entry includes `items` in key order, `citations`, `usability`, an `unsupported` list and a reason in `why`. The scorer requires two perfect scores with no unsupported claims. An ineligible reply fails. An interrupted or unstarted route stays outside scoring. With no eligible answers there are no reviews.

Collection uses `python -m benchmarks.long_papers.photo_day run` once at the frozen revision on the [isolated worker](../isolated-worker/README.md). It requires a clean checkout, a matching product tree and an unused study directory. Preserve any existing attempt, even on failure. Replaying the same observations makes no model calls.
