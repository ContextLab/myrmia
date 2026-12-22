# Both volunteer files were correct and neither reached the organizer

Open the [interactive record](walkthrough.html) locally. Start with the exact [user request](case/request.txt), download [shifts.txt](case/project/shifts.txt) and inspect each of the six model calls. Optional commentary explains the choices. The page contains all 48 trace events and 22 history entries, including a failed read and an empty directory listing and the final review. Expand each request to see the tools and messages.

## What happened

An independent author supplied the request, project and [grading key](case/key.json) before this [first attempt](../second-queued-trial.md) on 62578c380eb34a2bc79870cff702eda40a2eb36a. The observer prepared the sole worker with an empty load, registered it and submitted the original request and project. The key remained outside the project. No operator selected tasks, wrote instructions, answered a question or retried.

`Client.submit_prompt` returned an ID after 4.022 seconds. Waiting for this run alone took another 12.005 seconds and returned a failed run. Both files were marked `candidate_only`. The initial and reopened traces, history, submissions, results, usage and file inventories matched byte for byte. No publication was committed.

| Call | Events | Input | Generated | Observation |
| --- | --- | ---: | ---: | --- |
| Draft | 14–16 | 723 | 184 | The planner proposed no subtasks. It supplied correct individual totals but an incorrect combined 335 minutes. Myrmia discarded the proposed instructions and check as incompatible with the route. |
| Read | 24–27 | 867 | 40 | The writer asked the workspace for shifts.txt. It got a missing file error. |
| List | 29–32 | 928 | 31 | The directory appeared empty. The supplied project and task workspace were distinct. |
| Write | 34–38 | 974 | 426 | The writer used the embedded data, computed 330 minutes and wrote both files in one response. |
| Acknowledge | 40–42 | 1,427 | 188 | The writer acknowledged both receipts and explained the canceled shift. |
| Verify | 46–48 | 813 | 64 | The reviewer claimed the CSV omitted Sam. Its own input included `Sam,80` between Theo and Jo. |

Every request contained the full 223-byte source. The reviewer also saw the two complete candidates. Its response started with `**FAIL**`. The version 2 parser expects the bare status, so Myrmia recorded NO VERDICT and stopped without repair. Parsing the Markdown would still leave a false rejection.

Two independent grading agents first failed the empty delivery, then checked the internal calls and candidates. Both found the CSV correct. Mina worked 100 minutes, Theo 90, Sam 80 and Jo 60. The note thanked the group, reported 5 hours and 30 minutes, and named only Mina and Theo. These assessments were separate from the run. This observation and the [bakery failure](../queued-trial-results/README.md) cannot establish a general failure rate.

## Accounting

Each call to local `qwen4:35b-a3b-dflash2-nvfp4` used the default auto policy, which sent `none` for reasoning. The server context was 262,144 tokens. Input totaled 5,732 tokens including 3,277 cached. The server reported 933 generated tokens. Service took 15.908 of 16.027 elapsed seconds. Ten of 16 calls remained, the ledger reconciled and charges were zero. The submission and observation limits were 600 and 660 seconds.

The public copy shortens internal identifiers and preserves payloads, visible answers, tool calls and source bytes. Chromium checks at 390 and 1280 pixels covered keyboard navigation, optional commentary, payloads and replies, source download, reload and back navigation. The [separate effort study](../effort-review-results/README.md) used the bakery case.
