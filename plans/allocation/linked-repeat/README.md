# What happened when Myrmia asked fewer questions?

**One of four requests was solved.** All three earlier clarification stops disappeared. Only the shuttle user received a correct answer. Two attempts ended in verification errors. One wrong table was published again, even though the reviewer received a warning identifying the inconsistent counts.

[Explore all 12 calls](index.html) · [Inspect the warning and approval](index.html#4/3) · [See four fresh requests](../linked-fresh/README.md) · [Review the plan](../linked.md)

| Unchanged request | Earlier first outcome | Revised first outcome | Seconds |
| --- | --- | --- | ---: |
| [Flyers](index.html#1/1) | [Asked how to round](../support-results/index.html#1/2) | Missing verdict | 361.50 |
| [Shuttle](index.html#2/1) | [Asked about a daily rate](../support-results/index.html#2/2) | Correct $135 | 117.13 |
| [Garden](index.html#3/1) | [Asked which note governs](../support-results/index.html#3/2) | Invalid approval quotation | 161.77 |
| [Welcome kits](index.html#4/1) | [Wrong leftover counts](../support-results/index.html#4/2) | Same two errors published | 106.29 |

Both graders agreed on every first outcome, draft and checker judgment. The [earlier run](../support-results/README.md) delivered zero solutions. The four planning payloads and public plan replies were identical across builds. In both studies Myrmia withheld the proposed instructions and checks. All four writer prompts changed. The revised writers each produced a draft. Both scoped reviewers and both ordinary reviewers received the original requests. The attached notes and packing log reached the relevant writers and checkers. No reviewer requested repair, so there was no live numbered recheck or dismissal.

## Where the user still has work to do

* **Flyers.** The [writer](index.html#1/2) produced $54 for separate rounding and $36 if pooled. It then endorsed separate billing because pooling was unspecified. The reverse is equally true. The [checker](index.html#1/3) summarized the two readings in a CASES line, with multiple numbers per string and no PASS. Myrmia reported the missing verdict. The user still needs a qualified answer or clarification.
* **Shuttle.** The [writer](index.html#2/2) correctly assigned two vans at dawn and one at noon. The [checker](index.html#2/3) quoted the separate-departure requirement as its basis and copied the $135 headline exactly. The returned text matched the reopened file.
* **Garden.** The [writer](index.html#3/2) flagged the conflict separately but told the visitor either site was an option. The notes do not establish that. The [checker](index.html#3/3) tried to approve by quoting the entire draft with literal line breaks inside a JSON string. The caller saw an error containing review text and received no published draft. Fixing only the quotation would risk delivering bad advice.
* **Welcome kits.** The [planner](index.html#4/1) again supplied expected remainders in its proposed check. Even with that suggestion withheld, the [writer](index.html#4/2) made the same mistake. The [checker](index.html#4/3) saw Myrmia's arithmetic observation at the end of its message. The first row implies 82 kits and the second 83. The checker approved by quoting the correct 74-kit headline. The reopened file still gives 0 notebooks and 1 pencil left. At 74 kits the correct counts are 82 − 74 = **8 notebooks** and 167 − 148 = **19 pencils**. The 2 postcards left are correct.

The only matching table discrepancy was delivered to the fourth reviewer. No arithmetic observation was omitted for space. The first three reviews had no matching discrepancy. The graders identified one supported approval, two unsupported approvals including the rejected garden quotation, and one unclear judgment. Neither verdict-format failure lost a fully correct draft. The only user-ready success was the shuttle calculation.

All 12 calls confirmed the same model and stopped normally, within their generation limits. There were 16 application messages, 6,662 input tokens and 4,994 generated tokens. Public replies retokenized to about 1,867 tokens. The first outcomes took 746.69 seconds total, plus 110.55 seconds of server startup. There were no blocked starts, timeouts, tool reads, approval requests or manual interventions. External inference fees were $0.

[Public records](observations.json) · [Inputs and grading keys](cases.json) · [Frozen settings](freeze.json) · [Protocol snapshot](protocol.txt)

## How to read these results

The [reviewed plan](../linked.md) fixed both sets of four requests and withheld keys before the first dispatch. These are two diagnostic sets on one revised build. The repeat reuses the [earlier requests](../support-results/README.md) exactly. The [fresh set](../linked-fresh/README.md) comes from an independent author. I checked likely routes, arithmetic and visible requirements before dispatch. The repeat can show a change in behavior on a familiar request. With one attempt per build, no randomized pairing and variable machine load it cannot isolate a prompt effect. Both sets are too small for an accuracy estimate.

The [launcher](../../../benchmarks/twenty/pilot.py) used two clean installations of build `e0a3ef5` and separate initial client states, one per set. It ran requests 1–4 in order with the [same observer](../../../benchmarks/twenty/observe.py), automatic planning and reasoning, `Client.ask`, one registered worker and `sole_model=True`. Only the prompt and attachments went to Myrmia as task inputs. Each request had 16 calls and 600 seconds. No manual decomposition, edits, answered questions or substituted attempts. No model outputs were executed. The records include application messages and public replies. They omit private reasoning and provider template expansion, and shorten model paths to filenames.

The requested local file was `Qwen4-35B-A3B-Q4_K_M.gguf`. We used one CPU slot, eight threads, context 32,768, no warmup and no prompt caching. The freeze files record filename, file metadata, launcher settings and code hashes. There is no weight digest. The server reported 56,376,690,560 parameters despite the name. Offline tests ran concurrently. Reported seconds measure time to first outcome. Startup is separate. Generated tokens include any non-visible output. Retokenizing the public replies gives estimates only. The difference can include framing. It is not an exact reasoning count.

Two fresh graders independently recorded outcome grades against the frozen keys before inspecting the model calls, assignments, checks and reopened files. Only a correct normal return counts as a solution. A decision-required exception counts as Question even if asking was the correct action. We also assess whether the user needed to intervene. Graders could see the keys. They did not grade a masked comparison of two builds. The notes and arithmetic in this report are retrospective.

## What changed inside Myrmia

The writer now sees one instruction about asking the user. It can provide a draft with uncertainty or conditional answers when permitted. A question command still stops work. The reviewer checks dependent values against the appropriate group and source units. For some plain integer Markdown tables [a helper](../../../myrmia/table_checks.py) can flag an inconsistent multiplication or two different counts implied by the rows. It uses surplus review space after source evidence, generation and earlier drafts. The reviewer decides whether the relationship applies. None of these changes alters the acceptance parser.

In [offline tests](../../../tests/test_final_text_records.py) we held 48 older reply sequences fixed under revised instructions. The earlier inventory review now sees a warning about two implied counts, 82 and 83. Correcting both remainders removes the observation. Reusing the original PASS still publishes the wrong table. Reusing the three questions still stops delivery. The remaining outcomes retain their prior decisions, including the two existing word-limit failures. This verifies what Myrmia sends and how it handles replies. It cannot predict live model behavior. [Additional scripted checks](../../../tests/test_linked_results.py) cover a correction, prior drafts and file reads, tight windows, false positives, missing information and genuine user responses.

## Reproduce the checks

The walkthroughs start with the original user request. Select any numbered call to inspect the exact messages and response. Open the optional commentary, grades, timeline or download. The public audit checks the frozen requests, protocol, scripts, usage, records and pages. Local checks also compared traces with the client database and source hashes. These checks cannot authenticate the original machine.

From the repository root with Python 3.12 and Playwright Chromium installed, use the following offline checks.

```sh
for study in linked-repeat linked-fresh; do
    python3.12 benchmarks/twenty/pilot_report.py --study "$study"
    python3.12 benchmarks/twenty/pilot_browser.py --study "$study"
done
MYRMIA_OPENJEV=off python3.12 -m unittest tests.test_linked_results tests.test_final_text_records
MYRMIA_OPENJEV=off python3.12 benchmarks/twenty/replay.py
```
