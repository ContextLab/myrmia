# Did requiring an explanation prevent the wrong approval?

**No. The user still received a wrong inventory table.** The checker now had to explain the discrepancy. It explained two valid capacity estimates, then approved invalid leftover counts. Across the four repeat requests Myrmia delivered zero correct solutions, down from one in the [last run](../linked-repeat/README.md).

[Explore the 13 calls](index.html) · [See the inventory approval](index.html#4/3) · [Compare four new requests](../verdict-fresh/README.md) · [Read the plan](../resolution.md)

| Unchanged request | Previous outcome | First outcome with this build | Seconds |
| --- | --- | --- | ---: |
| [Flyer quote](index.html#1/1) | Missing PASS | Four evidence lines before PASS, error | 370.36 |
| [Shuttle](index.html#2/1) | Correct $135 | Missing scope evidence, error | 116.97 |
| [Garden tour](index.html#3/1) | Invalid quotation | Decision required | 170.63 |
| [Welcome kits](index.html#4/1) | Wrong leftovers | Same errors published | 134.38 |

## What the reviewer did

* **Welcome kits.** The [plan](index.html#4/1) and [writer](index.html#4/2) both used each item's separate maximum to compute leftovers, even though the proposed check stayed out of the writing prompt. The [reviewer](index.html#4/3) received the log and the only arithmetic warning in this set. It quoted the notebook inventory correctly, mentioned the 82 and 83 capacities and identified the actual limit of 74. The log never authorized different assembly runs. The reviewer approved by quoting a heading. The reopened file leaves 0 notebooks and 1 pencil. Assembling 74 kits leaves **82 − 74 = 8 notebooks** and **167 − 148 = 19 pencils**. The 2 postcards are correct. The user must recalculate two rows.
* **Shuttle.** The [writer](index.html#2/2) computed two vans at dawn and one at noon. The [checker](index.html#2/3) exactly quoted the $135 total but skipped the required explanation of the separate departures. The user received an error despite supplying everything needed. This was a correct draft lost to formatting.
* **Flyers.** The [draft](index.html#1/2) labels the $54 assumption and gives the $36 alternative, then asserts an unsupported convention. The [checker](index.html#1/3) treats the rounding clause as specifying the billing unit. It gives two BASIS lines and two CASES lines. The error reports a missing approval because the second line must be PASS. PASS actually appears on line five and its quote also differs from the draft. The user still needs a conditional quote or the shop's policy.
* **Garden.** The [checker](index.html#3/3) correctly rejected a draft sending the visitor to one unconfirmed location. Its claim that the visitor would miss the tour was speculative. The [repair](index.html#3/4) asked which note to trust. Choosing a confirmed location needs that information, but the requested provisional reply could flag pending confirmation. The decision exception leaves the user to resolve it.

Two independent graders saved first outcomes against the withheld keys before inspecting the calls. They agreed on all four outcomes, five writing turns and four checker judgments. One supported approval failed parsing. Two attempted approvals lacked support, one blocked and one accepted. One valid rejection led to a question. No numbered recheck or dismissal occurred. Nothing was omitted for lack of warning space. Both staff notes and the inventory log reached their respective writers and reviewers.

## Replay and live behavior diverged

Replaying 56 earlier Myrmia sequences with fixed model replies changed only two decisions **relative to replay on the preceding build**. Both earlier inventory approvals lacked EXCEPTION and now stopped. In the live run Qwen supplied that record.

Compared with the original live outcomes, two other returns also stop in replay. The [first](../twenty-results/index.html#19/reference/3) and [second](../twenty-results/index.html#19/candidate/3) board updates were 77 and 76 words. The preceding build already enforced the 75-word limit. The [replay](../../../tests/test_final_text_records.py) ends after the three recorded calls in each case. No reply exists for a further repair.

On these four repeated requests all initial planning and writing payloads matched the preceding build. All planning replies matched and all writing replies differed. None proposed child tasks. A single attempt per build cannot isolate the effect of a prompt change.

After the live runs, offline review found that a Unicode minus sign or space-grouped thousands could make a different value count as a required integer. The parser now keeps those numeric tokens intact. All eight saved sequences replayed with the same messages and caller outcomes after that change. The live records still describe the frozen build.

## What was measured

All 13 sends confirmed the selected model and finished normally. There were 17 application messages, 7,828 input tokens and 5,979 generated tokens. The public replies retokenized to about 2,145 tokens. Total time to first outcomes was 792.32 seconds, plus 70.31 seconds of startup. Offline tests ran concurrently. No blocked starts, timeouts, additional file reads, external inference fees or manual interventions occurred.

[Records](observations.json) · [Inputs and keys](cases.json) · [Frozen settings](freeze.json) · [Protocol](protocol.txt)

The [launcher](../../../benchmarks/twenty/pilot.py) ran the repeat first and the [fresh set](../verdict-fresh/README.md) second, each from a clean installation of `d19773d` and a separate empty initial client state. Both sets used `Client.ask`, automatic planning and reasoning, one worker with `sole_model=True`, 16 calls and 600 seconds per request. Only the original prompt and attachments supplied the task. No questions were answered, outputs executed or runs substituted. A correct normal return counts as a solution.

Both sets used the local file `Qwen4-35B-A3B-Q4_K_M.gguf`, eight CPU threads, one slot, context 32,768, no warmup or prompt caching. The server reported 56,376,690,560 parameters despite the filename. We checked the returned model identifier and file metadata. No weight digest was recorded. Generated counts include non-visible output. The difference from retokenized replies can include framing and cannot measure reasoning exactly. These small diagnostic sets cannot estimate overall accuracy or speed.

## Inspect or reproduce the checks

Open a walkthrough at the request, then select any call to see its application messages and public reply. Commentary and grading are separate. Downloads include the timeline. Local model paths are shortened to filenames. The record excludes hidden reasoning and server template expansion. We compared local traces with the client database, checked input hashes and reopened delivered files. The public checks verify record consistency without authenticating the original machine.

Run from the repository root with Python 3.12 and Playwright Chromium installed.

```sh
for study in verdict-repeat verdict-fresh; do
    python3.12 benchmarks/twenty/pilot_report.py --study "$study"
    python3.12 benchmarks/twenty/pilot_browser.py --study "$study"
done
MYRMIA_OPENJEV=off python3.12 -m unittest tests.test_resolution tests.test_final_text_records
MYRMIA_OPENJEV=off python3.12 benchmarks/twenty/replay.py
```
