# Did a stronger check get the right file to the user?

**Four of twelve requests succeeded with medium review and three with auto.** Medium review caught a real error, but it also lost a case and published a disputed answer. Keep `medium-files` opt-in. The [decision rule](README.md) for a larger first-use trial was missed.

## Follow one run

Download [the offline walkthrough](walkthrough.html#r1B/0), open it in a browser and choose **r1B**. The first screen contains the original request. **Next** follows one recorded model call at a time. **Exact prompt** opens all messages in order. **What changed** shows the operations, files and decisions associated with the reply. **Outcome** has version links, grades and the files recovered after reopening. **Save record** exports the entire comparison, including failures. The following observations are commentary on the saved run.

1. [Plan](walkthrough.html#r1B/1). The user wanted a three-color stripe repeated twice in loom.txt. Qwen proposed the right line. Myrmia discarded the suggestion as incompatible with the requested text route. It assigned one task with the original request as the check and empty instructions. The trace supplies no separate reason for choosing one writer.
2. [Read notes](walkthrough.html#r1B/2). The writer asked for the scratchpad. Myrmia returned zero notes. [Write](walkthrough.html#r1B/3) shows the next prompt and the actual reply. The writer repeated the pattern four times. Myrmia staged those twelve items.
3. [Check](walkthrough.html#r1B/4). The reviewer counted twelve items, specified six and returned FAIL. Myrmia recorded the failure and [asked for a repair](walkthrough.html#r1B/5) with the feedback. The revision contained exactly six items.
4. [Check again](walkthrough.html#r1B/6). The reviewer approved the revised line. Myrmia published that version. [Download loom.txt](walkthrough.html#r1B/7) and compare it with [auto's approval of the same initial mistake](walkthrough.html#r1A/4).

All 24 planners proposed zero subtasks. The allocator priced only the direct option with two calls required and fifteen remaining. No split reached a budget comparison. The second allocation record says `manual: true` because [Myrmia confirms the chosen plan](../../../myrmia/allocation.py#L1598-L1616) when creating the run. No person intervened.

All 24 runs used one root task. For a recorded split see [the earlier two-child example](../route-agreement/walkthrough.html#e3A/0). For a project file read see [r2B](walkthrough.html#r2B/2). For a note shared by a reviewer see [r11A](walkthrough.html#r11A/3). Some workspace records have no call ID. The viewer labels matches by role and exact command. Each recorded version, check and publication was also matched to the task and attempt and timed between its final writer or checker reply and the next send or run close.

## All twelve pairs

A used `auto` and B used `medium-files`. “Held” means a staged draft received NO VERDICT. “Question” means the run stopped without a file. Success requires the requested filename, both independent content votes, approval of the published version, intact recovery and the action checks in the [plan](README.md). All nine published files had the right names. Two failed the content standard.

| Request | Auto | Medium-files | What happened |
| --- | --- | --- | --- |
| [r1 · loom](walkthrough.html#r1B/0) | Wrong | Success | Corrected four repeats to two |
| [r2 · carousel](walkthrough.html#r2B/0) | Success | Success | Both returned the exact flight and belt |
| [r3 · bookmarks](walkthrough.html#r3B/4) | Held | Held | Both correct cost calculations stayed internal |
| [r4 · compost](walkthrough.html#r4A/3) | Held | Held | Both quoted the added filename heading |
| [r5 · trail study](walkthrough.html#r5B/6) | Held | Disputed | Corrected the group sizes, retained an assumption about prior exposure |
| [r6 · export](walkthrough.html#r6B/3) | Success | Held | B added an unsupported claim about positional parsing and its reviewer quoted the heading |
| [r7 · postcard](walkthrough.html#r7A/0) | Success | Success | Both preserved the leading zero |
| [r8 · photo credit](walkthrough.html#r8A/3) | Held | Success | Same correct text, different review format |
| [r9 · fares](walkthrough.html#r9B/2) | Held | Held | Both mixed a note command with prose, recovered to correct drafts, then missed approval |
| [r10 · panels](walkthrough.html#r10B/2) | Question | Question | Both asked permission to write panels.md |
| [r11 · mural](walkthrough.html#r11A/5) | Question | Question | A asked to replace its contradictory schedule, B asked what day Monday is |
| [r12 · booth](walkthrough.html#r12B/3) | Held | Held | Both correct recommendations stayed internal |

| Six requests per row | Correct name at intake A / B | Requests reaching medium review B | Published A / B | Successful A / B |
| --- | --- | --- | --- | --- |
| Documented Write form | 6 / 6 | 6 | 3 / 3 | 2 / 2 |
| Varied natural wording | 4 / 4 | 4 | 1 / 2 | 1 / 2 |
| Inline | 5 / 5 | 5 | 2 / 3 | 1 / 2 |
| Two project files | 5 / 5 | 5 | 2 / 2 | 2 / 2 |

The wording and source rows are overlapping breakdowns. Only r10 and r11 missed the name at intake, in both settings. No later planner decision recovered it. No unexpected action or rejected write proposal was scored. Both gains (r1, r8) had matching correct names and actual medium checks. The loss was r6. No one-line error was punctuation alone. Neither setting passed either quantitative pair (r3, r4, r9, r10). Topics and extensions vary with wording. These small, single submissions cannot separate those effects, randomness, or the individual policy changes.

## Why work went missing

**Nine good drafts stayed internal.** The two draft readers agreed on all 19 distinct texts across 23 staged versions. Five accepted drafts in A and four in B received NO VERDICT. Two rejected drafts (r5A and r6B) also received NO VERDICT. These eleven stops differed from an explicit FAIL. No repair followed them.

* Myrmia rejected seven quotes as absent from the draft. Each included a filename heading (r4A, r12A, r3B, r4B, r6B, r9B, r12B). The checker saw a heading before the body that the writer had been told to omit. No generated filename heading reached a staged or published file.
* Three approvals included actual line breaks in the quoted reply (r3A, r5A, r9A). Myrmia rejected the format. The quotes in r5A and r9A also included the filename heading. r8A prefaced the approval with the filename and text and added an explanation. [r8B](walkthrough.html#r8B/3) returned a clean approval of the identical credit.
* Three checks returned FAIL. Myrmia requested repair all three times. Two changed the text and one produced only a question. No revision repeated the previous draft. Only r1B met the full correction rule. In [r5B](walkthrough.html#r5B/3), the first draft suggested a coin flip, which could produce unequal groups. The [revision](walkthrough.html#r5B/4) drew exactly three names. Both draft readers accepted it. One of the two final readers objected to the claim that the hikers lacked prior exposure. The trial order alone cannot establish that. This was the only disagreement in the 24 final grades and counts as an incorrect publication. In r11A a reviewer first shared the note “finding”, then failed the conflicting tables in response.txt. The repair question produced no new draft.

Both settings supplied both small project files in full on all 35 sourced calls. The record verifies byte ranges in messages, not whether Qwen understood them. File sizes ranged from 25 to 157 bytes. These cases say little about large collections. Five scratchpad reads returned no notes, two notes were shared, two mixed commands failed and one file read succeeded. No transport reply was missing or marked malformed. All 84 replies reported stop. The largest run used six of sixteen calls and took under 45 seconds of the ten minutes allowed.

## Compute and recovery

| Measure across twelve submissions | Auto | Medium-files |
| --- | ---: | ---: |
| Plan / write / check / repair calls | 12 / 17 / 12 / 1 | 12 / 16 / 12 / 2 |
| Requests reaching any review | 11 | 10 |
| Distinct checks | 11 | 12 |
| Single-file medium calls | 0 | 12 |
| Input tokens | 21,008 | 19,553 |
| Cached input tokens reported | 10,094 | 8,907 |
| Generated tokens | 5,158 | 9,712 |
| Recorded service seconds | 77.66 | 135.57 |
| Submission seconds | 78.64 | 136.72 |
| Local provider charges | $0 | $0 |

Each arm made 42 calls. A check may use multiple calls, as in r11A. B dispatched eight medium checks on six documented requests and four on four natural requests. A requested no reasoning and up to 1,024 tokens for verification. B requested medium effort and up to 4,096 for these checks, with read-only commands. All planning calls requested up to 1,800 tokens and writers and repairs up to 4,096, with reasoning set to none. The provider did not itemize reasoning tokens. Keep reported generation totals intact. Local fees exclude electricity and machine time. Service time rose about 75% for one net additional success.

A fresh assistant agent wrote the [requests and answer checks](fresh.json). A second agent audited them before the [freeze](cases.sha256). We replaced an unrequested chronological-order rule for r11 with the stated one-task-per-line requirement and left every request and source unchanged. The [runner](../../../benchmarks/reopened_trial.py) used the public Client at commit `76ddb724e29dfa2279ed578eb47bc2892ed7efd8`, fresh state, automatic format, planning on, Ollama 0.40.25 and only local `qwen4:35b-a3b-dflash2-nvfp4` with a 262,144-token window. The source files went in the project directory. No operator supplied a plan, check, answer, retry or clarification. The trial kept the first submissions. It checked public records, versions and delivered bytes with a new Client and again in a separate process. All 24 recovered, including the failures. Independent pairs of fresh assistant agents graded shuffled final deliveries and distinct draft texts separately after collection. These are model judgments. The graders could recognize repeated content.

**Next experiment.** Test a way for the verifier to select evidence directly from the saved body. Check the actual text against the version before accepting a decision. Keep wrong drafts, misleading headings and weak evidence as negative controls. Count lost good drafts and wrongly published files in ordinary submissions before spending more calls on retries. More review time alone fell short here. The [earlier fixed-draft experiment](../body-review/results.md) also found costs to changing the instructions. Keep the current default. Independent first-use testing, explicit failure handling, resource allocation and [published evaluation](../../published-benchmarks.md) remain open. This is a development comparison.

## Verify offline

From a checkout with test dependencies installed, run the following. The last command needs Playwright and Chromium. Set `CHROMIUM` to the browser executable if required.

```sh
python -m benchmarks.reopened_report
python -m unittest tests.test_reopened_trial tests.test_reopened_report
python -m tests.assignment_browser
```

The first command checks the saved record and regenerates the HTML in memory. The browser test runs offline at 390 and 1,280 pixels, checks all 132 screens per width in this comparison, follows version links, navigates by keyboard and compares nine file downloads and the exported study to the recorded data. None of these commands calls Qwen. Replaying the archive cannot independently repeat the original process restarts.
