# What happened to the requested file?

**Neither setting delivered a requested file in four attempts.** Each preserved both missing-input errors. Qwen approved all four lunch drafts, including three with timing errors. The controller published each as `response.txt`. No attempt reached a medium review. This comparison cannot establish whether changing review effort helps.

[Open the walkthrough](walkthrough.html) locally in a browser. From GitHub, download the HTML first. Choose a request and operator. Use **Next** to follow events in order. **Exact prompt**, **Model response** and **What changed** jump within a call. Each step shows the requested and reported model, node, file ranges, available command instructions, recorded actions and effects. Open **Observer commentary** for interpretation where available. The report runs offline.

## Three places to start

* [Lunch recommendation, A2](walkthrough.html#A2/0) starts with the caller's actual wording and both inputs. The requirements record contains no filename, even though the prompt says `lunch-plan.txt`. [The reviewer tries to write it](walkthrough.html#A2/3). Myrmia rejects that command. [The next prompt](walkthrough.html#A2/4) includes the rejected reply and the error. The reviewer now approves the text. [Outcome](walkthrough.html#A2/5) shows what a caller could download. Compare the name with the request.
* [Saturday notice, A1](walkthrough.html#A1/2) shows a shared note, a receipt confirming storage and [a follow-up question](walkthrough.html#A1/3). In [C1](walkthrough.html#C1/2), Qwen combines a note and a notice. This violates the single-command format twice. The text remains visible in the replies. No notice became a file.
* [Missing meeting notes, D3](walkthrough.html#D3/0) goes straight from the request to the error. The CLI provided the missing filename. The saved stop had no model, run or allocated budget.

Every writing attempt used one root task. For an example with children, open [Volunteer notes](../paired-return/walkthrough.html#FO4/0) in the earlier study.

## First attempts

The [plan](README.md), [operator instructions](packet.txt) and [checks](cases.json) were frozen before use. A and B used the same maintainer procedure. C and D each used a different first-time agent with the installed wheel and public documentation. Each pass used a fresh home and state per case, automatic planning and local Qwen4 35B as the sole model. No one changed the requests, answered questions or retried intake. The settings ran in A, B, C, D order.

| Pass | Setting and operator | Saturday notice | Lunch recommendation | Missing notes |
| --- | --- | --- | --- | --- |
| A | Default, maintainer | Permission question | Content passed, wrong name | Recovered |
| B | Medium-files, maintainer | Year question | Said 10 minutes late, wrong name | Recovered |
| C | Medium-files, independent | Two invalid operations | Said 10–20 minutes late, wrong name | Recovered |
| D | Default, independent | Permission question | Said 10 minutes late, wrong name | Recovered |

**What the planner handed over.** All eight plans proposed zero children. No separate reason for that choice was recorded. Myrmia kept the proposed title, cleared the instructions and replaced the suggested check with the user request. The recorded reason was “incompatible with the requested text route”. Neither proposed instruction nor proposed check appeared verbatim in the worker prompt. The transitions are visible in **Compare the proposed and assigned instructions**. A file name in the planner's response did not repair the earlier requirements record.

**What reached review.** Myrmia recognized `saturday.txt` at intake in all four notice attempts. B and C have a recorded assignment for the single-file policy, but no candidate reached review. For lunch, all 13 sends contained both original files in full, 341 and 264 bytes respectively. No lunch requirements record recognized a named output. All four used ordinary verification. The five review sends include A2's extra turn. The service reported a matching model on all 25 calls. Each requested reasoning level was `none`. No single-file review binding, medium dispatch, read chain or medium approval existed to validate. The configured setting alone earns no treatment credit.

**Where the checks failed.** The cheaper vendor could arrive no earlier than 12:10 p.m. against an 11:50 a.m. deadline. Both graders agreed that only A2 avoided an unsupported timing claim. All four selected the correct vendor, gave the required totals and met the individual lunch criteria. The extra incorrect claim disqualified B2, C2 and D2. Each ordinary PASS quoted real published text. The quoted passages did not include the three incorrect delay estimates. There were four wrong-name publications, including three with content errors, and no published notices.

**Scoring.** Two fresh graders each saw a different shuffled order of the original tasks, inputs, checks and current file text or an absence marker. For case 3 they saw the original CLI streams with the submission ID masked. Each returned 56 decisions and separate unsupported-claim votes. Both had to agree on every check. The explicit missing filename satisfied the alternative wording in the second error criterion. The no-file criterion was checked separately against the record. The walkthrough preserves both sets of reasons. A correct filename requires the entire requested relative path after removing the internal artifact and attempt prefix.

| Measure | Default A + D | Medium-files B + C |
| --- | ---: | ---: |
| Positive content passed | 1/4 | 0/4 |
| Correct named file delivered | 0/4 | 0/4 |
| Wrong-name publications | 2 | 2 |
| Recovered missing-input stops | 2/2 | 2/2 |
| Actual medium review sends | 0 | 0 |
| Calls | 13 | 12 |
| Input / generated tokens | 9,563 / 2,597 | 7,903 / 2,265 |
| Recorded service seconds | 42.916 | 31.840 |
| Invocation seconds | 43.85 | 32.74 |
| Timeouts / provider charge | 0 / $0 | 0 / $0 |

| Pass | Notice calls / seconds | Lunch calls / seconds | Missing calls / seconds |
| --- | ---: | ---: | ---: |
| A | 3 / 13.08 | 4 / 16.42 | 0 / 0.10 |
| B | 3 / 4.92 | 3 / 9.87 | 0 / 0.10 |
| C | 3 / 7.53 | 3 / 10.22 | 0 / 0.10 |
| D | 3 / 4.72 | 3 / 9.43 | 0 / 0.10 |

Changing settings gained zero deliveries for each task and operator role. The maintainer lunch lost one content pass and used one fewer call. Both independent lunches failed content. The independent notice changed from a question at default to invalid operations at medium-files. The maintainer notices both ended in questions. All writing attempts left 12 or 13 calls of 16 within ten minutes. The records show no exhausted call allowance or transport timeout.

Invocation intervals include process startup and sometimes operator inspection. Service time includes local transport and recording. A1 started cold with a 4,096-token fallback estimate at planning. Its worker and all later model stages recorded 262,144. A fast later trial cannot isolate a setting effect. The order, different operators, cache and model variability are confounded. Preparation, inspection outside intake, grader effort, electricity and hardware costs are excluded. These are small real-use diagnostics, separate from [published benchmarks](../../published-benchmarks.md).

## What was recovered

All twelve first public traces matched the CLI and the reopened Client. Observers checked original and candidate bytes, publications and stopped submissions, two browser connections per width, keyboard navigation and downloads at 1280 and 390 pixels with restarts. All four available files matched across retrievals. A decision to withhold a draft, a rejected command and a stopped input remain distinct. Trace downloads use the original Client serialization. The board serializes numbers differently, so compare parsed traces and check its separate byte hashes. No model reasoning text was reconstructed.

* A and B supplied `--queue` on the missing-file CLI command. C and D omitted it. All four stopped before worker selection. Their setting is supported by registration only.
* C handled an unrelated filesystem warning during setup and corrected a browser locator on a copy. In C2, after the completed run, its script failed while serializing Python paths. The original trace, usage and current file were already saved. Public inspection of the closed copy recovered both originals and the candidate before opening the board. The recording script exited 1. No repeat submission occurred.
* D renamed a setup script that shadowed a standard Python module. Its preliminary directory, instruction-reading and rename commands lack individual timestamps. It corrected a browser locator on a closed copy and an inspection assumption about an absent cost field on the stopped submission. All intake streams and timings are preserved.
* Independent operators used public observation scripts. Their stdout can include those inspections. The walkthrough includes invocation scripts and abbreviated local paths. Screenshots, private state and full operator workspaces stay local. The public report can recompute the joins, file hashes and grades. It relies on observer comparisons for private restarts and CLI matches.

## Reproduce without new inference

Use the checkout containing this report. The pre-intake revision was `58c57b491350487b455ba3b303e33d082c36ae13`. Python 3.12.11, Ollama 0.40.25 and `qwen4:35b-a3b-dflash2-nvfp4` were used. The outcome includes the wheel, plan, model and procedure digests. Run the browser check with Playwright installed and CHROMIUM pointing to a local executable.

```sh
python -m benchmarks.single_return.report
python -m unittest tests.test_single_return tests.test_single_return_report
python -m tests.single_return_browser
```

The report uses the board's trace reader inside a standalone page. The browser checks 49 screens and 28 downloads at each width. For future work, test filename recognition at intake with fresh requests and the transition from a note or question to a saved notice. Keep the original attempts closed and the default unchanged. Neither arm met the delivery threshold.
