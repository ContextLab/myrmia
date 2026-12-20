# Did the checker see the mistake it was asked to verify?

**Yes on both candidate rechecks. Neither correction reached the caller.** The reference returned two correct solutions in four starts. The candidate returned one. Each also raised a relevant clarification. Three correct revisions were lost to blank lines in approvals. No wrong solution was published. Keep the delivery checkpoint open.

| Original request | Reference `ba9dfc7` | Candidate `f5ad080` |
| --- | --- | --- |
| [Mug crates](clock01.html) | [91.40 s](clock01.html#reference-strict-01) · 10 → 9, error | [114.71 s](clock01.html#candidate-strict-01) · 11 → 9, error |
| [Banner clips](clock02.html) | [91.39 s](clock02.html#reference-strict-02) · $13 → $104 returned | [85.85 s](clock02.html#candidate-strict-02) · $26 → $104, error |
| [Picnic headcount](clock03.html) | [11.99 s](clock03.html#reference-strict-03) · Relevant question | [11.80 s](clock03.html#candidate-strict-03) · Relevant question |
| [Audio editing and file](clock04.html) | [49.49 s](clock04.html#reference-strict-04) · Returned 332 | [55.73 s](clock04.html#candidate-strict-04) · Returned 332 |

Start with [the clip purchase](clock02.html). Compare the [reference reply](clock02.html#reference-strict-02-event-73) with the [candidate prompt](clock02.html#candidate-strict-02-event-71) and [reply](clock02.html#candidate-strict-02-event-73). The two checkers agree on what the eight packs cost. The candidate puts PASS on line three. This is the only pair where the builds differ in delivery.

## Where the answer went

* **Crates.** Both planners suggest rounding each color separately. Both writers find eight blue crates plus six white. They then subtract five and get ten on the reference and eleven on the candidate. Both checkers identify the exact mistake. Both repairs give nine. Both final reviewers quote the rule, calculate the right total and correctly mark the correction `FIXED`. Both separate the evidence, PASS and disposition with empty lines. The parser expects PASS on line two, stops at the first gap and reports “Missing approval verdict.” The caller never gets nine.
* **Clips.** The shortage is 29 × 7 + 16 − 37 = 182 clips. Both writers round up to eight packs, then give $13 and $26 respectively for eight packs at $13 each. Both checkers catch this. Both repairs produce $104. The reference receives three consecutive approval lines and publishes. The candidate gets an empty second line and stops. Comparing the two checker replies reveals a formatting difference even though the substantive decisions agree.
* **Picnic.** The plan suggests labeled alternatives and a question. The prompt allows either. Both writers ask whether the six helpers are included in the 34 attendees. This is the right distinction between 68 and 80 tacos. Neither writer supplies the counts. Each caller sees the question in a decision-required `PromptError` and a failed run, before any checker call. Continuing this route requires a user reply. We left the questions unanswered.
* **Audio editing.** The complete 151-byte file reaches both planners in a JSON sample. Each writer and checker also gets the inline file. Both planners solve the problem despite instructions to leave it to the writer. Their suggestions include 332. Both writers give exactly those digits. Independent calculation by either writer is unverified. Both checkers cite the first row, support 49 interview minutes at $3 and 37 music minutes at $5, and approve the exact answer. The bare-number requirement is met.

All eight planners propose one task without children, with identical replies within each pair. Myrmia accepts both clip plans despite the Markdown fences around their JSON. The picnic plans ask for both options and a question even though the user allowed either. Tentative suggestions reach writers. They are absent from all ten checker sends.

## Did the correction process work?

The six initial checks caught four genuine mistakes and approved two correct answers. Each repair writer saw the original draft and feedback. All four rechecks saw the full objection and current draft. The two reference rechecks saw descriptions of the mistake, including a quoted fragment for crates. The two candidate rechecks additionally received the entire earlier answer, matched to the failed attempt and numbered in the prompt. Both recorded `included`. All four correctly used `FIXED` with exact current excerpts. Only the reference clip correction earned credit for a delivered repair. There were no unsupported approvals or unnecessary objections. The three formatting stops blocked substantively correct answers.

Neither arm encountered a mistaken objection requiring `DISMISSED`. The reference feedback already named each wrong value. This comparison establishes what the model received. It cannot tell us whether the extra draft helps distinguish a bad objection from a successful repair. On the candidate, missing drafts and limited context have offline coverage only. These short requests do not test large-file navigation or collaboration across child tasks.

## How to inspect a run

Each page starts with the exact user prompt and any attachment. Pick a build, then select a prompt or reply in the call index. On each checker reply, open **Recorded decision** or jump to the draft it checked. Links to older drafts let you inspect them even on the reference build. Only the messages on the **send** event establish what a model saw. The separate commentary sections are my reading of the events. The first stop shows what the Python caller actually received, including exceptions. Each attempt has a JSON download.

## What was held constant

A fresh author supplied four requests, one file and criteria before implementation. Neither the key nor the comments were supplied to Myrmia. The [reviewed plan](../rechecks.md), observer, setup, builds and inputs were frozen before launch. The [observation records](observations.json) include their hashes. Each install used the public Python `Client.ask` with one worker, `sole_model=True`, automatic reasoning, default planning, 16 calls and 600 seconds per request. The caller provided only the original prompt, worker selection and the audio table for request four. No supplied subtask prompts, forced repairs, answers to questions, edited replies or repeat attempts.

The reference ran first. Each build started with fresh state and its own local CPU server on an Apple M2 Max. Within a build, four requests ran in order sharing state. One slot, four threads, 32,768 context, no prompt cache or warm-up. The worker reported `Qwen4-35B-A3B-Q4_K_M.gguf` and 56,376,690,560 parameters. The name and count differ. We can confirm the requested and returned file identifier and server metadata. The file name alone cannot establish the parameter count or provenance of the weights.

The reference includes the [earlier wording change](../independent-review.md#after-the-comparison). The candidate adds [paired draft history](../../../docs/checks.md#evidence-in-a-recheck), revised instructions and stricter checks on answer excerpts. Four paired requests, shared model, fixed order, variable host load and different generated drafts limit interpretation. These observations cannot separate model ability, prompting and harness effects. They leave the [practical evaluation](../../planning-and-resources.md#5-show-what-happened-and-measure-the-change) and [published benchmarks](../../published-benchmarks.md) open.

## Resources and limits

| Group | Seconds | Sends / replies | Input / output tokens | Cached input | Queue / service s | CPU prompt / generation s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Reference | 244.28 | 15 / 15 | 7,348 / 3,005 | 0 | 0.02 / 243.84 | 108.99 / 134.61 |
| Candidate | 268.09 | 15 / 15 | 7,838 / 2,893 | 0 | 0.01 / 267.72 | 123.69 / 143.82 |

Elapsed totals use unrounded measurements from opening the client through the first return or exception, including discovery on the first request. Separate server startup took 63.60 and 23.39 seconds respectively. Some offline tests overlapped the reference run. CPU columns show server-reported elapsed processing time. Every send got a matching identity and a normal stop. No call timed out, hit a length limit or reported cached tokens. The phase forecasts had at most two eligible earlier observations. These runs give little evidence about calibration. Local inference fees were $0.

Planning requested 1,800 response tokens, writing and repair 4,096, with reasoning off in both settings. Checkers requested 1,024 response tokens, 1,024 reasoning tokens and eight framing tokens. The server reported combined generation. Counting the visible replies on copies afterward estimated 1,394 reference and 1,463 candidate tokens. The remainders of 1,611 and 1,430 include framing, stops and any reasoning. Exact reasoning counts are unknown.

## Verify the evidence

Run `python3 benchmarks/audit_answer_checks.py` from the repository root. The [offline audit](../../../benchmarks/audit_answer_checks.py) checks three studies, including matching prompts, criteria, files, limits, identities, payloads, accounting, downloads and return hashes. For this study it also checks the original prompt and file in each applicable send, links reviews to drafts, compares recorded decisions and prior-draft visibility, and checks which attempts published. This is a consistency check. It cannot authenticate private state or grade the work. Local model paths are shortened before publishing and hashing payloads. Hidden reasoning and provider internals are excluded.

The three returned artifacts reopened byte for byte, including on copies of state. Browser checks at 390 and 1,120 pixels compared all eight downloads, 38 message bodies, 30 replies and eight first outcomes against the records and exercised keyboard navigation and filters.

Three plan rounds and two implementation rounds with fresh reviewers preceded the comparison. Implementation review found a compact JSON array being treated as a single comma-grouped number. Tests now distinguish numbers in arrays from numbers inside strings. Two further independent graders each read every application message, reply and outcome, checked the original records and opened files, and agreed on all eight classifications.

## After the comparison

The [offline follow-up](../rechecks.md#follow-up-after-the-frozen-comparison) makes the spacing rule explicit. Version 3 now diagnoses an internal blank line in an approval as a spacing error. The grammar stays strict. Mocked replays of all three problematic reply sequences still stop. Separate controls changing only the empty lines in each final reply pass. The controls and new instructions were introduced after all live runs ended. Whether these instructions help the model in live use remains unmeasured.
