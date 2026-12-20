# Did checking the requested quantity help?

**Two of four users received correct answers**, up from zero in the [previous run](../verdict-repeat/README.md). The clearest change came on inventory. The initial mistake recurred. This time Myrmia showed the reviewer what one common production run would imply, requested a revision and delivered the corrected table.

[Explore the 15 sends](index.html) · [Watch the inventory repair](index.html#4/3) · [Next four repeats](../result-followup/README.md) · [New requests](../result-new/README.md) · [Plan](../results.md)

| Same request | Previous first outcome | First outcome here | Seconds |
| --- | --- | --- | ---: |
| [Flyer quote](index.html#1/1) | Invalid approval | Unclear rejection | 399.39 |
| [Shuttle](index.html#2/1) | Lost correct draft | Correct $135 | 59.18 |
| [Garden](index.html#3/1) | Decision required | Decision required | 165.75 |
| [Welcome kits](index.html#4/1) | Wrong leftovers | Correct after repair | 338.81 |

## What changed for the user

* **Welcome kits.** The [planner](index.html#4/1) suggested wrong balances. Myrmia withheld its suggested check. The [writer](index.html#4/2) independently reported the same 0 notebooks and 1 pencil left. Both assume different production runs. Myrmia computed a possible common maximum of 74 from the draft and showed the [checker](index.html#4/3) that 82 − 74 leaves 8 notebooks. The checker supplied the other correction, 167 − 2 × 74 = 19 pencils. Its alternative suggestion to relabel the column for independent schedules would not meet the request. The [repair](index.html#4/4) used the shared count and correctly left 2 postcards too. The [recheck](index.html#4/5) saw the earlier draft, marked the objection FIXED and quoted the new heading. That quote alone cannot establish the values. The new heading also falls outside the table detector. Both graders verified the returned numbers independently.
* **Shuttle.** The [checker](index.html#2/3) used the new one-line PASS BASIS form, including an escaped multiline excerpt. It quoted the fare and capacity. Its explanation applies the separate-departure rule stated in the next sentence of the request. Two vans at dawn and one at noon cost $135. The returned answer matched the reopened file.
* **Flyers.** The [planning call](index.html#1/1) timed out after 90 seconds. Myrmia continued unaided. The [writer](index.html#1/2) calculated $54 separately and $36 pooled, then called separate billing standard practice and ended with an unconditional $54. The [checker](index.html#1/3) identified the unsupported assumption but omitted FAIL. The caller got an error. Confirming a single price still requires the shop's rounding policy.
* **Garden.** Both notes reached the writer and checker. This time the draft chose the kiosk. The [rejection](index.html#3/3) correctly challenged that choice but also demanded an unrequested route-map detail. The [repair](index.html#3/4) asked the user to choose a source. A provisional draft could have left the check-in location open.

The two independent graders agreed on all outcomes, six writing turns and five checker judgments. Three objections were substantively valid, including the unparsed flyer objection. Both approvals were supported. No proper draft was lost to review syntax in this set. The only detected table discrepancy reached the first inventory reviewer. No warning was omitted for space. No dismissal occurred.

## Replay and live evidence

Replaying 64 older Myrmia sequences changed two decisions compared with replay on the preceding build. The [latest inventory approval](../verdict-repeat/index.html#4/3) stops because a stock figure cannot support separate use. The [prior invoice approval](../verdict-fresh/index.html#1/3) now requests removal of the extra paragraph. No subsequent reply exists in either sequence. Only a real new run can demonstrate a repair.

Compared with archived live outcomes, two [earlier inventory approvals](../verdict-repeat/README.md#replay-and-live-behavior-diverged) and two earlier board updates already stopped in replay under the preceding rules. Other caller outcomes stayed the same. The [tests](../../../tests/test_final_text_records.py) keep historical message checks separate from applying current rules.

## Measurements

There were 15 sends and 19 application messages. Fourteen responses confirmed the selected model and ended normally. Those responses account for 9,813 input tokens and 5,671 generated tokens, with about 2,186 retokenized public reply tokens. **Whole-run token counts are unknown.** The planner timeout has no receive event, reported identity or usage. The walkthrough labels that absence and retains the null fields. Total time to first outcomes was 963.13 seconds plus 127.81 seconds for startup. The offline test suite overlapped part of this run. The trace cannot isolate the cause of the timeout.

[Records](observations.json) · [Inputs and keys](cases.json) · [Settings](freeze.json) · [Protocol snapshot](protocol.txt)

## Shared method

The [plan](../results.md) fixed all twelve inputs and keys before inference. We used three clean installations of build `d4702ed` with separate initially empty states. The [launcher](../../../benchmarks/twenty/pilot.py) ran the two groups from the previous study, followed by four independently authored requests, each group in order. The [observer](../../../benchmarks/twenty/observe.py) supplied the original request and attachments to `Client.ask`. No grading keys, manual splits, answered questions, edits, reruns or outside repairs. We did not execute generated code. Two new graders per group independently saved first-outcome grades before inspecting application messages, replies, decisions and reopened files. Only correct normal returns count as solutions. Outcomes from single attempts cannot isolate a prompt effect or estimate general performance.

Automatic planning and reasoning used one local worker with `sole_model=True`, 16 calls and 600 seconds per request. The selected file was `Qwen4-35B-A3B-Q4_K_M.gguf`. The server reported 56,376,690,560 parameters despite the filename. Identity checks use the model identifier and file metadata, with no weight digest. The CPU server used one slot, eight threads and context 32,768 without prompt caching or warmup. External inference fees were $0. Local compute took time. Generated counts include non-visible tokens. The difference from retokenized replies can include framing and cannot measure exact reasoning use.

## Inspect the evidence

Each page opens at the original request. Choose a numbered call to inspect what Myrmia sent and what came back. Commentary and grades are optional. Downloads preserve the timeline. Model paths are shortened to filenames. The record excludes private reasoning and server template expansion. Local checks compared submission traces against the database and checked source hashes. The public audit checks record consistency without authenticating the original machine.

From the repository root with Python 3.12 and Playwright Chromium installed, run these offline checks.

```sh
for study in result-repeat result-followup result-new; do
    python3.12 benchmarks/twenty/pilot_report.py --study "$study"
    python3.12 benchmarks/twenty/pilot_browser.py --study "$study"
done
MYRMIA_OPENJEV=off python3.12 -m unittest tests.test_results tests.test_resolution tests.test_final_text_records
MYRMIA_OPENJEV=off python3.12 benchmarks/twenty/replay.py
```
