# What changed on the four failed requests?

**Two correct answers reached users, up from zero. A third return violated an explicit instruction.** All three checkers used the single example they received. One request never reached a checker.

[Explore all 10 calls](index.html) · [Source quotes across files](index.html#4/3) · [Incorrect approval](index.html#2/3) · [Recorded events](observations.json)

| Request | Previous attempt | This attempt | Seconds |
| --- | --- | --- | ---: |
| [Sketchbooks](index.html#1/1) | [Missing explanation](../evidence-repeat/index.html#1/3) | No answer after timeout | 90.09 |
| [Volunteer lunches](index.html#2/1) | [Unusable approval](../evidence-repeat/index.html#2/3) | Wrong return | 368.64 |
| [Field supplies](index.html#3/1) | [Failed recheck](../evidence-repeat/index.html#3/5) | Correct | 289.62 |
| [Workshop packs](index.html#4/1) | [Cited filenames](../evidence-new/index.html#2/3) | Correct | 262.72 |

## What the user received

**Sketchbooks.** Planning timed out at 90 seconds. The server still reported prompt processing at 84.34 seconds. Myrmia classified the request as unresolved, so [the error ended the request](index.html#1/1). The user must retry or work out both balances. There was no test of the approval format here.

**Volunteer lunches.** Planning spent 9.83 seconds queued and 80.17 in service before the timeout. The classified text question qualified for automatic fallback. The [writer](index.html#2/2) calculated $432 and $540 correctly, then recommended budgeting $540 pending confirmation. The user explicitly asked to leave the choice open. The [checker](index.html#2/3) used BASIS as shown and cited a valid discount rule. It overlooked the recommendation, which the user would have to discard. A correct arithmetic check was insufficient.

**Field supplies.** This time the [writer](index.html#3/2) correctly reported no shortfall on the first try. The [checker](index.html#3/3) received a conditional calculation at four visits. It quoted the original independence rule and explained the six and nine visits. No repair or user input was needed. The writer changed too, so this is a different review situation from the previous run.

**Workshop packs.** The [writer](index.html#4/2) calculated two zero balances. The [reviewer](index.html#4/3) received two quote slots in comparison order. It quoted the Bookbinding booking in file 1 and the Printmaking booking in file 0, justified four and six sessions, and quoted both answer rows. Expand the recorded evidence locations to see the original byte ranges. This is direct evidence of the model using the two-source form. Both bookings were available in full. No user intervention was needed.

## Measurements

Two graders agreed on all labels. The three files matched their returns. The 10 sends contained 14 application messages. All eight received replies confirmed the selected model. Those replies accounted for 5,694 input tokens, 3,988 generated tokens and approximately 1,008 retokenized visible tokens. Both planner timeouts lack a reply, identity confirmation and usage. Total token counts are unknown. Time to first outcomes summed to 1,011.06 seconds, plus 113.08 seconds of server startup. Offline tests overlapped part of the repeat. The records cannot isolate the cause of the timeouts.

[Inputs and keys](cases.json) · [Settings](freeze.json) · [Frozen plan](protocol.txt)

## Shared method

The [plan](../format.md) fixed the eight requests and grading keys before inference. Two clean installations of build `61ac1f9` had separate initially empty states. The [launcher](../../../benchmarks/twenty/pilot.py) ran these four previous failures followed by [four independent new requests](../format-new/README.md). The [observer](../../../benchmarks/twenty/observe.py) supplied each original prompt and attachments once through `Client.ask`. It withheld the keys. No manual splits, answered questions, edited replies, extra attempts or outside repairs. Two fresh graders per set saved first-outcome grades before examining the full process, evidence and reopened files. Only correct normal returns count as solutions. The walkthroughs preserve the prompts, calls and outcomes separately from optional commentary.

Automatic planning and reasoning used one local worker, `sole_model=True`, 16 calls and 600 seconds per request. The CPU server used eight threads, one slot and a 32,768 context. It reported 56,376,690,560 parameters for `Qwen4-35B-A3B-Q4_K_M.gguf` despite the filename. Model identity relies on the identifier and file metadata without a weight digest. External inference fees were $0. Generated tokens can include framing and non-visible work. Exact reasoning usage is unknown.

## Check the records

With the repository test environment and Chromium installed, run these commands from the project root.

```sh
for study in format-repeat format-new; do
    python3.12 benchmarks/twenty/pilot_report.py --study "$study"
    python3.12 benchmarks/twenty/pilot_browser.py --study "$study"
done
MYRMIA_OPENJEV=off python3.12 -m unittest tests.test_review_format tests.test_final_text_records tests.test_resolution
```
