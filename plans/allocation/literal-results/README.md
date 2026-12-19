# Does a valid verdict mean the answer is right?

**Three answers reopened. Only one satisfied the frozen criteria.** The [discount example](clock02.html) shows the remaining problem. The checker quoted the exact number in the draft but did not establish which discount applied. Returning a valid verdict makes that error visible to the user.

[Correction plan](../first-pass.md#verification-correction-after-the-frozen-run) · [Original ten attempts](../first-results/README.md) · [All three records](observations.json)

## What changed

The earlier checker instruction ended in `PASS "exact excerpt" (JSON)`. In this build the linked text prompt says to avoid default guesses and ends with

> Only FAIL with fix or PASS "exact excerpt" (JSON string). No Markdown, objects or commentary.

The parser still requires the same evidence and rejects commentary following an approval. The writer, model settings, call budget and original user requirements stayed under the same protocol. These new requests were authored independently. They do not repeat or replace any attempt in the earlier series.

## What the user received

Each link opens the original prompt, both actual calls, the first outcome and the published artifact. Expand optional commentary for an assessment. The criteria were withheld during inference.

| Request | Actual result | What the checker quoted | Independent result | Seconds |
| --- | --- | --- | --- | ---: |
| [01 · Library shelves](clock01.html) | `**12**` | `12` | Right number, fails the bare-number requirement | 64.1 |
| [02 · Workshop discount](clock02.html) | $115 with a calculation | `$115` | Assumes a single group discount | 46.5 |
| [03 · Seed drawer](clock03.html) | Four quoted herb names in order | The entire answer, including escaped quotes and newlines | Correct content and format | 25.0 |

For the discount, $120 minus $5 once gives $115. Applying $5 to each of three people gives $105. The writer supplied one reading without qualification. The checker gave no observable indication of the alternative. No clarification was requested. The library verdict quoted a correct substring while ignoring surrounding characters. A check that verifies an excerpt can miss a whole-response format violation.

All three approvals followed the protocol, all three quotes matched, and all three results reopened byte for byte from copies of the saved states. Two independent readers examined all six calls and outcomes. The seed drawer was the only fully usable delivery. Do not infer that the prompt change caused the difference between series. The tasks, samples and machine load differed.

## Conditions and limitations

Build `e9a1cb70f18e86aa50ada70c836b28f066e40352` ran from a separate offline installation and fresh state with the [same diagnostic settings](../first-results/README.md#what-ran). Every call used the sole Qwen4-35B-A3B Q4_K_M worker and returned the matching identifier. The model size discrepancy remains unresolved. Neither series included a repair, external help, an evaluator retry or a paid call. Both preserved each request and its initial result.

The server loaded in 23.45 seconds. The three jobs took 135.54 seconds, with less than 0.01 seconds queued, 135.34 in service, 20.38 processing prompts and 114.88 generating replies. All six calls finished with no cached input, totaling 917 input and 1,444 generated tokens at USD 0. Reasoning counts remain unknown. No profile had the three preceding examples required for a phase forecast. This series cannot measure forecast accuracy. Offline test processes shared the machine. The full delivery evaluation remains open.
