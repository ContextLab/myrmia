# Could the user get the answer this time?

**One of four requests succeeded, previously zero.** The chair rental checker used the existing source rule. Neither new evidence format appeared in any reply. Two correct answers still failed at review. A third answer needed a repair that fixed a false shortage but changed the table layout.

[Explore 14 calls](index.html) · [Inputs and grading keys](cases.json) · [Records](observations.json) · [Settings](freeze.json) · [Frozen plan](protocol.txt)

| Request | Earlier attempt | This attempt | Seconds this time |
| --- | --- | --- | ---: |
| [Sketchbooks](index.html#1/1) | [Planner timeout](../result-followup/index.html#2/1) | Missing explanation | 140.31 |
| [Catering](index.html#2/1) | [Bare amounts](../result-followup/index.html#3/3) | Invalid approval | 177.63 |
| [Field supplies](index.html#3/1) | [One team's bookings](../result-new/index.html#2/3) | Missing explanation after repair | 317.54 |
| [Chair rental](index.html#4/1) | [Bare amounts](../result-new/index.html#3/3) | Correct return after planner timeout | 361.19 |

## What the checks did

The [sketchbook planner](index.html#1/1) appended a correct worked answer to its JSON. Myrmia recorded null plan fields. The solver independently produced 39 and 17. The [checker](index.html#1/3) saw a question about four versus six sessions but omitted the required source and explanation. These groups had stock left, so the new two-booking option did not apply. The user had explicitly described independent groups.

The [catering writer](index.html#2/2) used prose this time. It priced only the volunteer lunches and correctly left the choice between $432 and $540 open. Its reviewer sent `PASS PASS` and an inexact excerpt without BASIS or CASES. There were no table rows to quote.

The [first field supplies reviewer](index.html#3/3) correctly rejected a claim that Housing needed extra guides. The writer had calculated that 180 covered the bookings exactly. The marked-up negative zero prevented a simple integer check. The repair added two columns, removed the flag and triggered a warning. The [recheck](index.html#3/5) got the earlier draft and correctly marked the shortage fixed. It accepted the changed layout and omitted EXCEPTION despite the visible independence rule. The two-quote route needs named bookings with digits. This note used numbers written as words.

The [chair planner](index.html#4/1) hit its 90-second cutoff. The text request qualified for fallback. The [reviewer](index.html#4/3) cited the all-inclusive pricing rule and quoted the bold $322. The $414 alternative also checked out. The reopened file matched the return. This was the only published answer.

The three unsuccessful requests had enough information. The user received errors and would have to retry or do the work. No one was asked to clarify. Both graders agreed on the outcomes and checks. One counted the planner's extra table as another draft. We count only the solver's reviewed candidate for that request and retain both assessments in the walkthrough.

## Measurements

There were 14 sends and 18 application messages. Thirteen replies confirmed the model, with 8,422 input tokens, 6,161 generated tokens and about 1,758 retokenized visible reply tokens. Whole-run counts are unknown because the timeout has no reply, reported identity or usage. First outcomes took 996.67 seconds in total plus 123.71 seconds to start the server. The offline suite overlapped part of this set. The cause of slow service is uncertain.

## Shared method

The [plan](../evidence.md) fixed eight requests and their grading keys before inference. Two clean installations of build `016aa41` had separate empty initial states. The [launcher](../../../benchmarks/twenty/pilot.py) ran these four repeats in order, then [four independently authored requests](../evidence-new/README.md). The [observer](../../../benchmarks/twenty/observe.py) passed each original prompt and attachments to `Client.ask` once. It withheld the keys. No manual splits, answered questions, edits, retries or outside repairs. Two fresh graders per set saved their first-outcome assessments before inspecting internal calls, decisions and reopened files. Only correct normal returns count as solutions. These selected single attempts cannot establish a causal effect or general success rate.

Automatic planning and reasoning used one local worker with `sole_model=True`, 16 calls and 600 seconds per request. The server reported 56,376,690,560 parameters for `Qwen4-35B-A3B-Q4_K_M.gguf` despite the filename. Identity checks used the identifier and file metadata without a weight digest. The CPU server used one slot, eight threads and a 32,768 context. External inference fees were $0. Generated counts include non-visible tokens. The difference from retokenized replies can include framing. Exact reasoning usage is unknown.

## Check the records

From the repository root with the project test environment and Chromium installed, run

```sh
for study in evidence-repeat evidence-new; do
    python3.12 benchmarks/twenty/pilot_report.py --study "$study"
    python3.12 benchmarks/twenty/pilot_browser.py --study "$study"
done
MYRMIA_OPENJEV=off python3.12 -m unittest tests.test_evidence_links tests.test_final_text_records tests.test_resolution
```
