# Can one verdict cover the whole answer?

**Two of four previously failed requests returned correct answers.** The other two produced correct repairs that the user never received. Both independent graders agreed on all first outcomes and checker judgments.

[Explore all 16 calls](index.html) · [Original requests and keys](cases.json) · [Full records](observations.json) · [Settings](freeze.json) · [Frozen plan](protocol.txt) · [New requests](../whole-new/README.md)

| Request | Previous outcome | First outcome here | Seconds |
| --- | --- | --- | ---: |
| [Volunteer lunches](index.html#1/1) | [Unwanted recommendation](../format-repeat/index.html#2/3) | Correct, no preference | 202.09 |
| [Bike hire](index.html#2/1) | [Two approvals](../format-new/index.html#1/3) | Correct, one approval | 123.25 |
| [Studio clay](index.html#3/1) | [Insufficient evidence](../format-new/index.html#2/3) | Error after repair | 271.56 |
| [Ferry tickets](index.html#4/1) | [Three approvals](../format-new/index.html#3/3) | Error after repair | 112.43 |

## What the user received

The [catering writer](index.html#1/2) calculated $432 if both groups qualify together and $540 if they count separately. The last sentence kept the choice open. The [review](index.html#1/3) gave one approval for both cases. The neutrality rule was active and did not intervene. Only the separate replay of the old answer showed that the new rule would have requested a repair.

The [bike writer](index.html#2/2) began each sentence with the fee arrangement, then gave the total. The [review](index.html#2/3) quoted the ambiguous delivery fee and explained both the $90 and $78 outcomes in one record. The writer and checker received the original request independently of the planner's proposed solution.

## Why two correct repairs stopped

* [Clay](index.html#3/3) included an extra paragraph that misrepresented the per-session amounts. The checker caught both faults. The [repair](index.html#3/4) left just the correct table. The [recheck](index.html#3/5) marked the objection fixed but omitted the required EXCEPTION. It cited an unchanged row. The two booking notes establish five and four sessions. The example asked for a single source clause, and the supported two-quote form still misses “has booked.” Both files, the earlier draft and the warning were present. This case exposes a limitation in how Myrmia lets the checker cite evidence.
* [Ferry](index.html#4/3) received a valid rejection for bold formatting. The number check also appended a reminder. The [repair](index.html#4/4) returned plain 96. The [recheck](index.html#4/5) supplied two BASIS lines despite the one-pair example. Neither quoted the per-ticket rule. It marked the objection DISMISSED even though the old draft visibly used bold. The duplicate records stopped processing before Myrmia could accept that judgment.

The graders disagreed on whether to call each flawed first draft partial or wrong. I counted clay as wrong because its prose contradicts the sources and ferry as partial because only its formatting was wrong. Both grades and the decisions are in the downloads. Four of six checker messages had usable syntax. The other two included one sound judgment about the corrected table and one unsupported dismissal. No user clarification was necessary. The two errors left the user to retry or recover work.

## Shared method

The [plan](../whole.md) fixed the requests and scoring keys. Two separate clean installations of commit `3a085e7` started with empty states. The [launcher](../../../benchmarks/twenty/pilot.py) ran the four repeats, then [four independently written requests](../whole-new/README.md). The [observer](../../../benchmarks/twenty/observe.py) sent only the original prompt and any attachments once through `Client.ask`. No manual routing, extra attempts, replies to questions or editing of model output. Two fresh graders per set saved first-outcome grades before examining all messages, evidence, actions and reopened files. Only correct normal returns count as solutions. The walkthroughs open at the original request. Optional commentary and grades were added after capture.

Automatic planning and reasoning used one local worker with `sole_model=True`, 16 calls and 600 seconds per request. The CPU server used eight threads, one slot and a 32,768-token context. It reported 56,376,690,560 parameters for `Qwen4-35B-A3B-Q4_K_M.gguf` despite the filename. Identity checks use the selected file metadata and model identifier. No weight digest was taken. External inference fees were $0. The reports preserve application messages and public replies. They omit private reasoning and server template expansion. Generated tokens may include hidden work and framing. Exact reasoning counts are unknown. Offline testing overlapped parts of the trials, so timing includes possible contention.

The repeats took 709.33 seconds to first outcomes plus 118.73 seconds of startup. All 16 sends confirmed the selected model. There were 20 application messages, 9,014 input tokens, 5,999 generated tokens and an estimated 1,639 visible reply tokens. No timeout occurred. Selection for previous failure and variation between runs preclude a causal interpretation.

## Check the records

Run from the checkout with the test environment and Chromium installed.

```sh
for study in whole-repeat whole-new; do
    python3.12 benchmarks/twenty/pilot_report.py --study "$study"
    python3.12 benchmarks/twenty/pilot_browser.py --study "$study"
done
MYRMIA_OPENJEV=off python3.12 -m unittest tests.test_whole_answer tests.test_final_text_records tests.test_resolution
```
