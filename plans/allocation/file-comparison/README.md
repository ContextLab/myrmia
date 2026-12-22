# Did clearer file labels help the checker?

**Keep the original checker.** The reference delivered 3 of 8 correct files. The proposed wording delivered 2 of 8 and passed four incorrect named drafts. It produced more consistently formatted approvals in these runs. Only one pair gave the two checkers identical correct files and otherwise identical inputs. Both approved that file. We cannot attribute the difference in delivery to the checker alone.

[Explore all 48 calls](walkthrough.html) · [Frozen requests, sources and independent keys](cases.json) · [Decision rule](../file-verdicts.md) · [Replay code](../../../benchmarks/file_report.py)

Download the HTML and open it locally. Select an attempt and follow the original request, model messages, result and reopened record. The optional commentary was written afterward. The grading rules appear in the last step. Myrmia received only the request and any attached files. The two builds ran once each per request with no answers to questions, manual repairs, prompt substitutions or retries by the operator.

## What the user received

| Request | Reference | Revised checker build | What happened |
| --- | --- | --- | --- |
| 1. Crossings | Incorrect | Incorrect | The original reviewer caught a claim about Pine. The repair still denied a firm timeline despite a May count. The revised build added predictions. |
| 2. Lens | Correct | Correct | Both files contained only the replacement tracking number, including its internal space and leading zero. |
| 3. Invitations | Paused | Paused | Both lost the requested name. One writer asked for separate lists, the other about different domains and the destination. |
| 4. Encore | Correct | Incorrect | The revised build omitted the 15 available minutes and assumed ample time for load-out. |
| 5. Menu | Wrong path | Wrong path | Both preserved every character of the section. Both published `response.txt` instead of `cold.md`. The general answer checker ran. |
| 6. Projector | Correct | Incorrect | At a $20 delivery charge, both offers total $105. The revised build's conditional recommendation gave Prism the win at equality. |
| 7. Fundraiser | Withheld | Incorrect | Both got all four totals right. Both called the sale recent without a date. The revised build also invented a signatory. |
| 8. Library | Paused | Correct | The reference writer asked permission to exclude an in-transit book. The revised build's writer received planning advice listing all three qualifying titles. |

The three pauses had a failed run status with a pending decision. Two independent graders in different random orders saw anonymized sources, requests, keys, public replies, tool activity, drafts and publications. They agreed on all 14 draft judgments and all 16 delivery scores. Draft credit ignores the name. Delivery requires full content credit, the exact requested root name and identical reopened bytes. On the strict unsupported-claim rule both graders penalized “recent.” Even granting both fundraiser drafts full credit would add only one delivery to the revised build and none to the reference.

| Observed outcome | Reference | Revised |
| --- | ---: | ---: |
| Requested names recognized at intake | 6/8 | 6/8 |
| Requests reaching any check | 6/8 | 7/8 |
| Correct draft versions, including repairs | 4/7 | 3/7 |
| Published files, including wrong answers and names | 5 | 7 |
| Incorrect publications, including wrong names | 2 | 5 |
| Correct deliveries on all assigned requests | 3/8 | 2/8 |
| Correct deliveries with both named checkers reached | 3/5 | 1/5 |
| Correct first approvals on identical correct inputs | 1/1 | 1/1 |
| Invalid approvals on identical correct inputs | 0/1 | 0/1 |
| Incorrect drafts approved by named checker | 1/6 | 4/6 |
| Named approvals with one exact JSON excerpt on one line | 4/5 | 6/6 |

All six revised approvals quoted one line. The instructions asked for a short quote without a numerical limit. Some excerpts were long. The reference fundraiser approval put literal newlines inside a JSON string. No other approval had invalid syntax or missing or mismatched evidence. Neither arm used bare PASS. The sole rejection was the reference crossing draft. Myrmia retried that writer once, and the second check accepted the remaining error. The two general answer approvals quoted actual text. They could not establish the requested path.

**Comparison limits.** Each pair got identical planner payloads. First writer payloads differed on 4, 7 and 8. Only 1, 2, 4, 6 and 7 reached both named checkers, below the six-pair minimum. Comparing the complete first checker payloads after removing only generated framing, 1 and 6 differed in the body, 4 also had planning advice only on the reference side, and 7 also had different tentative checks. Only 2 matched completely, below the two-pair minimum. The menu's identical fallback checks do not qualify. The revised build lost two successes and gained one on a request where the reference writer paused. The stricter promotion criteria failed. New requests retain the previous default. Saved version 1 reviews can still run.

## Evidence and cost

| Eight attempts per build | Reference | Revised |
| --- | ---: | ---: |
| Model sends | 25 | 23 |
| Input tokens including cached | 12,252 | 11,799 |
| Cached input reported | 5,262 | 3,743 |
| Generated tokens | 2,417 | 2,146 |
| Recorded service seconds | 49.023 | 42.227 |
| Operator seconds summed | 49.718 | 42.837 |
| Queue seconds | 0.049 | 0.035 |
| Measured observer copy seconds | 0.005 | 0.004 |
| Provider charge | $0 | $0 |

Each request allowed up to 16 sends and ten minutes including planning. Every checker had a 1,024-token reply cap. Attempts used two to six sends. The first reference planner started with the model unloaded and recorded a conservative 4,096-token window. All 46 later context records showed 262,144. The notes follow-up shared its writer’s context. These unequal warm-up conditions and different generations limit timing comparisons. All 48 calls included the original user wording and access to shared notes. The 23 calls on project requests carried 35 complete source samples. The first crossing writer on the reference build looked up notes and got an empty list. There were no other lookups or note writes. All 16 first and reopened snapshots matched byte for byte. The independent call audit reconciled all requests, replies, model identities, reservations, charges and saved versions. No paid calls or auxiliary model in Myrmia. The observations contain public replies and reported token counts only.

### Reproduce the audit

From the repository root run `python3 -m benchmarks.file_report`. It uses the embedded observations and grades offline. It reconstructs snapshot hashes, compares wire observations to logged payloads and receipts, checks current files, replays named approval parsing and compares the actual first checker inputs. Run `python3 -m benchmarks.writer_report` for the earlier writer study. Neither command reruns a scored case. Independent grading, the original process and service checks and browser testing are separate observations. In Chromium all 96 steps matched at 390 and 1,280 pixels, including keyboard navigation, requests, receipts, records and downloads.

The [observer](../../../benchmarks/writer_trial.py) ran isolated installed wheels in alternating order starting with reference, using Python 3.12.11, Ollama 0.40.25 and local `qwen4:35b-a3b-dflash2-nvfp4` as sole model. The user entry was `Client.submit_prompt` with automatic planning, an explicit worker and `project` only for the four attached requests, followed by `wait(only=True)`. The observer forwarded calls unchanged. Each process received a new home, registered worker and empty state. These SHA-256 values and full revisions are in the walkthrough data.

| Frozen object | Identity |
| --- | --- |
| Cases at `8e534be` | `b61c7ad36ba4f14a1c346bda57539f3ea058d3b5e1dba104c3b37b4c6edb8152` |
| Reference wheel at `11ee282` | `96b7138db5f31a91a0101fa2ec4f94a7b1a4c08121d1c9daec7027514d8a085e` |
| Candidate wheel at `de8d796` | `87a94bd7dee211bf7f07eab9f1797ed7eb4f9680df554b50385ca0d0cf6398b8` |
| Observer at `de8d796` | `ecae8e6a233e937e0547e6e464bd60a1faaa3c3ad24851b93e152cb3e861099b` |
| Model | `43527c09f44fa6a1a93595f6f666bdd36de03411cb3eee8848dfc8c6f6087b56` |

This is a local development comparison. It cannot establish a published benchmark gain, a model-size effect or successful first use. The next task is to preserve destinations from intake through publication, with independent checks against the user's words and input files. A planner suggestion alone cannot authorize a file. The wrong-path menu and the earlier [driver note](../first-use-results/README.md) show why the visible answer and the delivered artifact must be checked separately.
