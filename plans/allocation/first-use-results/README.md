# The answer survived. The requested filename did not.

**Neither operator received either requested file.** The maintainer recovered one accurate answer under the wrong name. The independent operator found both documented routes unaided and got two questions. Both operators recovered the missing attachment error. The [required shared success](../recovery.md) was absent. Keep Stage 1C open.

[Explore all six first submissions](walkthrough.html) by opening the downloaded HTML locally. Select an operator and task. Follow **Request**, each model call, **Result** and **Reopen**. Use Enter on links and expandable panels. Commentary is optional and was written afterward. The download links reconstruct the captured UTF-8 bytes. **Reopen** contains each full application trace. The prompt files had no trailing newline. The exact commands and Python source appear under **Operator entry**, with the fresh operator's private Python executable path shortened to `python`. **First experience** includes exit codes, terminal output and timestamps. A successful Python process exit can accompany a failed run.

## First attempts

| Operator | Notice | Driver note from two emails | Missing minutes |
| --- | --- | --- | --- |
| Maintainer | Asked permission to save | Published correct text as `response.txt` | Intake stopped |
| Independent agent | Asked permission to save | Asked whether to include Thursday | Intake stopped |

The [frozen requests and scoring checks](../recovery-cases.json) require both content and delivery at the requested root path. No operator supplied a decision, rewrote text, retried or renamed a result. Two graders saw the original requests, source material, criteria and recovered files in separate shuffled orders without operator identity or run metadata. They agreed on every score. Both operators achieved 0/2 on exact paths and 0/2 overall. Content alone scored 1/2 and 0/2 respectively. The missing attachment was a separate deliberate failure, recovered by 2/2 operators with no run, budget allocation, call or publication.

**Notice.** Both submissions recorded `closure.txt` correctly. The planner proposed one task in each. Myrmia discarded the proposed instructions and check as incompatible with text delivery. The worker saw the user's request, the notice and an explicit statement that Myrmia would save its reply. Both workers asked “May I save the notice as closure.txt?” Neither wrote a candidate. The board showed a blocked task. The stored run status was `failed` with an unanswered permission request. Fourteen calls remained.

**Driver note.** Both intakes left the output unresolved. Both planners named `flower-delivery.txt` and correctly linked each detail to its source. In each case Myrmia discarded the suggested instructions and check, retained the title and used the user request as the check. The text route expected `response.txt`. Every planner, writer and checker call saw both complete emails, 154 bytes each. The independent operator's writer stopped over whether to include the day. The maintainer's writer returned the following 124 bytes without a final newline.

```text
Delivery entrance: Courtyard gate on Birch Street (museum front steps under repair)
Arrival window: Thursday, 8:15–8:45 am
```

The verifier saw the request, text and sources. It quoted the first line and passed the candidate. Its prompt did not expose the actual publication path. The manifest's `published` status described the wrong target. The original request still named the intended file. Correct text and an internal pass were insufficient for delivery.

**Missing attachment.** Both CLI processes returned exit 1 and a submission ID. Both preserved `[Errno 2] No such file or directory: 'minutes.txt'`. The requested 16 calls and ten minutes were still visible in the options. No limits had been allocated.

## Reopening

The [operator packet](operator.txt) specified the interfaces, limits and evidence to save. The maintainer knew the scoring checks. The independent agent had a separate copy of the installed wheel, public guides and help, its own input files and a fresh home and state per case. It found queued CLI entry for the notice, Python submission with a project directory for the emails and the required CLI attachment flag for the error. No source access or route hints were provided to that agent. This measures one agent's discovery under these instructions. It cannot establish general usability.

For each case we compared the first public Python trace to the CLI trace, two board trace downloads and two Python reads after board shutdown. All 30 comparisons matched as parsed JSON, including identities, pending decisions, calls, deadlines, balances and errors. Independent audits compared the application records with the local database. These are self-recorded sends and receipts. There was no network capture. Both operators reopened the original emails byte for byte.

Each browser visit used a new Chromium session. The servers restarted between widths. The maintainer used focus and Enter at 1280 and 390 pixels. The independent operator used Tab and Enter at 1440 and 390. That operator first explored the desktop controls for the notice and restarted the board to download its trace. No request was resubmitted. The maintainer's first public read after the Python process exited, two later reads and both browser downloads of `response.txt` matched SHA-256 `7fb0342e19cbf70d7d47c72cb5c02687fcabc32153242697e073eb91718848a1`. The candidate and current publication matched too. Those five reads cover 1/1 actual publication. There were no CLI output bytes to compare or fresh-operator publication to recover. A first external read cannot prove the state inside an exiting process.

To repeat the inspection on your own settled state, use the [CLI](../../../docs/cli.md#save-one-text-file) with your ID, the [Python client](../../../docs/python.md#save-one-text-file) to open the complete storage reference, or the [board](../../../docs/board.md#find-the-delivered-files). Check the exact relative target. Look for a pending decision on a failed run. For intake errors without a run use the submission ID. The walkthrough works without the original state directories.

## Cost and recorded work

| Case | Calls | Input tokens | Generated tokens | Elapsed seconds | Model service seconds | Calls left |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| M1 notice | 2 | 514 | 153 | 10.348 | 10.074 | 14 |
| M2 emails | 3 | 1,967 | 141 | 4.601 | 4.453 | 13 |
| M3 missing | 0 | 0 | 0 | 0.093 | — | — |
| F1 notice | 2 | 514 | 122 | 7.081 | 1.844 | 14 |
| F2 emails | 2 | 1,290 | 154 | 2.294 | 2.171 | 14 |
| F3 missing | 0 | 0 | 0 | 0.090 | — | — |

M denotes the maintainer and F the fresh operator. Elapsed time spans request launch to process exit including the separate CLI wait. F1 includes five seconds between commands. Ollama reported no resident model before M1 and a loaded model before F1. Of the reported input tokens, 42/2,481 were cached for the maintainer and 1,788/1,804 for the fresh operator. These times do not compare operator efficiency. Nine local calls used 4,285 input and 570 generated tokens, with no separate reasoning count and zero billed dollars. There were no child tasks, shared note exchanges or native tool calls. Myrmia exposed scratchpad commands and, on the email task, project reading commands. A decision command consumed a call. All started runs used automatic planning, 16 calls and a single ten-minute deadline. No evidence here suggests exhaustion.

Both environments used CPython 3.12.11 and the same wheel from commit `571c010c9342b0b9bdac783a466cb961951507a6`, SHA-256 `8b8173f70857af97d07e9b444ce3dc2fbb334acfe236ac83a7d1577460cb9d91`. The public guides had Git tree `7ce8715dad668dc615374e20b7301aec2a270cda`. Ollama 0.40.25 served only `qwen4:35b-a3b-dflash2-nvfp4` for the trial, digest `43527c09f44fa6a1a93595f6f666bdd36de03411cb3eee8848dfc8c6f6087b56`, context 262,144 while loaded. Metadata was checked before and after each attempt.

Run `python3 -m benchmarks.recovery_report` in this checkout to check the saved data and reproduce the table from the embedded records. This checks internal consistency. It cannot replay a private browser visit or authenticate the original service. Keep these cases closed. Further work should distinguish a user's explicit request to produce text from a new decision requiring permission, and reconcile the planner's proposed destination with the user's original words before accepting a generic reply. Test both changes on fresh wording and retain controls that require a genuine user decision.
