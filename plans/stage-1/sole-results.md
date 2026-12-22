# What the two callers received

[Protocol](sole-model.md) · [Report design](report-plan.md) · [Original attempts](../stage-0/README.md) · [Earlier instrumentation](README.md) · [Next independent check](../allocation/ordinary-return/README.md)

**Neither task was solved.** The caller received a guide without working code for Figure 8. The tram question raised a verification exception. The observer recovered the same public files and records on restart. These are two previously exposed development cases, with no comparative or general performance claim.

## Follow a run

Open `.benchmarks/fixed-client/report/index.html` on the recording machine. Start with **Four tram rides** for a short example. **Reproduce Figure 8** shows a planner and thirteen consecutive file reads. Each example opens on the verbatim user request. **Start** moves to the first model call. Use **Next**, **Back**, the step selector or the left and right arrow keys. The last step shows exactly what the Python caller received.

Each step identifies the model and role. Open **Exact prompt** for every message in order, including previous replies and tool results. **Supplied files in prompt** separates byte ranges in those messages from file names, requestable text and archived binaries. Tram step 3 links the workspace draft. Review steps link matching current answers and earlier review drafts separately. **Tools offered** describes the instructions in effect. **Model response** preserves the returned text, with a button for longer replies. **What changed** gives the controller action, storage changes, other nodes, drafts, checks, published files and call budget. The count includes planning. The initial planning call in Figure 8 left 15 of the original 16 calls for the run. A text match alone does not establish a handoff.

**Call details & evidence** links to the full exchange and event log. **Full evidence** opens the original detailed viewer, now at `evidence.html`. Use **Walkthrough** to return. Old event and call links still open their detailed records. **Before** in that viewer shows the historical attempt. **Notes** adds optional analysis. The complete ZIP preserves input paths including the hidden file. Keep the report and downloads private. They contain original third-party material, unfiltered input text and local metadata.

The [guide design](step-view.md) covers these two complete recordings. There were no missing replies or child tasks in either recording. Separate scripted interface controls exercise a stop without a call and an attempt without a reply. The fixed-pair builder requires complete receipts and rejects incomplete archives.

## Figure 8 · 02

The exact [issue](https://github.com/llnl/DeltaUQ/issues/2) and 34-file tree match the [original register](../stage-0/observations.json). The [first observer](figure.html#original) stopped before submission because a text mapping could not express the project. The [earlier repeat](figure.html#R02) timed out. This time the original 755-byte title and body with all ten carriage returns and 25,565,149 bytes of project files entered through Python.

1. The service started with no loaded model. The draft used a fallback window of 4,096 and received the question, file count and access instructions. It returned `{"list":0}` without the required prefix. No workspace listing followed that response. The draft had no fields. The allocation records show only one option with zero children. The harness assigned the original question as its check.
2. The solver’s first payload indexed 17 of 34 files. It included a 3,000-byte sample of the notebook source and bytes 50,100 through 53,099 of the extracted paper text. The plot images and the implementation of the anchor sampler were absent. The local role window was now 262,144. Thirteen workspace commands read all 12,776 bytes of notebook source in order. The first 3,000 bytes repeated existing evidence. Only one separate source progress event was recorded. The workspace replies and later payloads establish the actual ranges. No scratchpad action appears.
3. That left one generation for the answer and one for review. The checker quoted the claim that the specific script was absent and approved the response. The caller received the same text as the saved version and publication. No execution was recorded.

Two independent graders inspected the original notebook, implementation and page 15 of the [paper](https://arxiv.org/abs/2207.07235). Both found partial guidance on all four criteria. The demo references and sample sizes were useful. The answer supplied two lines of pseudocode, no usable plot implementation or verified location, and no trained demonstration of anchor variation. Absence from the supplied checkout cannot establish what the authors have shared elsewhere.

Taking the first five rows from 200 would indeed give five observations. But the first 100 rows of the demo helper come from one cluster. Keeping 30 inference anchors while shrinking the training anchors to five or ten rows would index outside those rows in the supplied implementation. The model setup also precedes the proposed training loop. The shifted sinusoid differs from the reference on 0 to 10. There are no four fits, no five-point uncertainty plot and no comparison of measured spread with 200 observations. No runnable reproduction was returned, so execution and numerical diagnostics were unavailable. Nobody completed the code on the model’s behalf.

## Four tram rides · 10

> Starting at Quay, which stops can I reach after exactly four tram rides?

The [first Client run](tram.html#original) planned without attachments and hit a verification generation limit. The [board draft](tram.html#R12) and [subsequent split](tram.html#F10) are distinct submissions. The new Client received both original files in sorted order and went directly to one reviewed assignment. Its recorded reason was that a short question and the full text fit together. Both complete files appeared in all four payloads.

| Call | What happened |
| --- | --- |
| Solve | Opened with eight stops, ended with six and included two stops from ride three. |
| Verify | Rejected the inconsistency, then described the six as correct. |
| Repair | Produced contradictory lists. The last one ended with Museum, Park, Abbey and Canal. |
| Verify | Saw the prior draft as JSON. Wrote PASS with five prose points. The controller required a numbered disposition of the previous objection and an exact quote. It recorded NO VERDICT and raised PromptError. |

Twelve calls remained. The returned error concerned the approval format. Neither candidate was published. Both graders confirmed that both drafts followed direction, used both sources and excluded the walking edge. Neither recognized that the first field is undefined, asked for clarification or stated the assumption required to combine the rows.

Under the frozen edition interpretation, edition 7 reaches Museum and Park, then Market and Grove, then Quay and Hill, then **Museum, Park and Abbey**. Edition 6 has no departure from Quay. Reading the numbers as compatible lines and allowing transfers would add Canal. The revised draft’s last list works only under a reading that allows combining those records. Nothing in the prompt resolves this choice.

## Accounting and limits

| Observation | Caller seconds | Observer seconds | Calls | Input | Cached within input | Generated | Service seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Figure | 57.206 | 57.852 | 16 | 100,708 | 81,770 | 1,010 | 56.420 |
| Tram | 29.964 | 30.074 | 4 | 5,894 | 157 | 1,603 | 29.804 |

The complete series took 89.747 seconds. Setup inside the client took 0.065 and 0.061 seconds. Auditing the captures took 0.046 and 0.007 seconds respectively. Peak client memory was 96,845,824 and 46,137,344 bytes. Free disk was 64.6 and 63.7 GiB before the calls, with the memory indicator at 90% and 65%. The shell timed the preliminary freeze at 0.303 seconds. Registration within the series took 0.314 seconds. Installation, wheel build, model-server memory, human time and independent grading time were not separately measured. Local inference was charged $0. The service did not separate reasoning tokens. These counts do not measure compute saved.

Each submission used its own process, new state and a default 16-call, ten-minute assignment. One registered worker, automatic planning, no supplied steps, reviewer instructions, replies or interventions. There were no children, cancellations, operator responses, extensions, held charges or unmatched receipts. The two allocation entries per case include a later internal manual flag. The actual caller supplied no division of work. A new ordinary natural split remains open. Neither run establishes independent named-file recovery or success on a published benchmark.

All 20 application payloads, service events and returned model identities matched the [registered settings](sole-model.md). Service snapshots identified the pinned digest and 262,144 context whenever loaded. These checks cannot independently observe server formatting, remaining context, private reasoning or other activity outside the captures. Different builds, formats and serving environments rule out attributing timing or quality differences to a single change.

## Repeat the inspection without sending a request

The checkout at `f36a2c7236815a0ed85c93526a3ff06f0aceea66` matched all 147 package files of the installed wheel in a fresh Python 3.12.11 environment. Its wheel came from the unchanged package tree at `f87282d`. The SHA-256 values below identify private files. The [public register](../stage-0/observations.json) contains the input and rubric digests.

| Record | SHA-256 |
| --- | --- |
| Wheel | `5bbec3966b47c75df65577f0c00b716855e241eb6a851e12a3695ae89de51723` |
| Frozen series | `4f4b1be930142241fbe43105bdabc595637cc3c1e02cf696281831961eb51ba6` |
| Figure settled trace | `8651d41281af471cb3e52a7a5c5209c322891b157093c8639d2762c914533e61` |
| Tram settled trace | `733483920861d2560462766be6f0def8b68d5650375babdce3afdc9205542b87` |

With the original local archives, from the repository root, choose a new output directory. The builder reads recorded data only. Set CHROMIUM to the local executable and use a Python environment with Playwright for browser checks.

```sh
python -m benchmarks.fixed_report .benchmarks/fixed-client/series .benchmarks/stage0 .benchmarks/fixed-client/replay
python -m tests.step_browser .benchmarks/fixed-client/replay .benchmarks/fixed-client/series
python -m tests.fixed_browser .benchmarks/fixed-client/replay .benchmarks/fixed-client/series .benchmarks/stage0
```

A public checkout can run `python -m unittest tests.test_fixed_client tests.test_fixed_report tests.test_step_view` without model access. Scripted controls include an unknown file request, failed review, pre-run stop, one-task success, pause, late settlement and reopening. They do not substitute for live model performance. The static viewer works offline. Live board reconnect and fresh operator usability are separate tests.

All 205 focused tests passed from the unpacked source distribution, along with 12 independent controls, strict documentation, wheel and source installations, and the existing delivery and verifier browser checks.

The guided browser check followed the start, all calls, the first caller result and restart in both cases at 390 and 1,280 pixels. It matched the original messages and replies, verified the displayed ranges against source bytes and messages, covered 201 event links and eight saved paths, and tested keyboard, history and evidence returns. The new landing page is under 500 KiB. The detailed offline evidence stays alongside it.

The detailed Chromium check covered 281 views, 312 distinct targets and 62 downloads per width at 390 and 1,280 pixels. It checked all 201 new events, the 17 original run events, 20 exchanges, tool returns, source and publication bytes, prior-draft and checker links, keyboard traversal, deep links and restart data. Earlier HTML files are copied exactly and historical anchors checked. The report discloses missing records and never runs generated code.
