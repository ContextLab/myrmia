# Did two operators get the files they asked for?

**Four of ten files reached the user.** Both operators got the museum caption from an inline request and the choir reminder from a directory. Neither got a file from individual attachments. Both deliberate missing inputs produced clear errors that survived restart. Both independent graders agreed on all 12 outcomes. Stage 1C still needs the same attachment request to succeed for both operators. This study also leaves live hierarchical reading unproven.

[Open the walkthrough](walkthrough.html#A1/0) locally or download the HTML file and open it offline. Choose an example and press **Next** to move one recorded model call at a time. Each call shows the model, node, exact messages, available files and commands, reply and changes. Use **Inputs**, **Response** and **Changes** to jump within a call. Open **Exact prompt** once to keep the messages visible. Select a file range for the precise excerpt. Under **Changes**, expand the underlying records for tool results, decisions and charges. Observer notes may discuss later outcomes. **What the user received** shows the caller output, downloads, unpublished drafts and both votes. Observer notes were added after the runs.

* [A4 · A successful file](walkthrough.html#A4/0) takes three calls. The writer distinguishes the revised rehearsal time and room from the old ones. Compare [A2 · Same request and sources as attachments](walkthrough.html#A2/0). No model sees that request.
* [A5 · A child searches the log](walkthrough.html#A5/0) ends in a question for the user. Compare [B5 · One writer handles the same job](walkthrough.html#B5/0). The draft contains the requested facts. The reviewer cannot approve it in the required format.
* [B6 · Missing input](walkthrough.html#B6/0) shows the exact CLI error. No worker gets a turn.

## First attempts

A was the maintainer. B was a fresh agent working in a separate installation from the [operator packet](packet.txt), installed help and public guides. The maintainer had seen the answer keys. B had no grading key, previous results or repository access. Both followed the same fixed order. A separate author supplied the three requests. The operators used the original text without added hints. No operator revised, retried or answered a request. Myrmia generated all worker prompts. The two graders saw the key and final outcomes in separately randomized orders, without the route or prior grades. Drafts earned no credit.

| Request | Interface | Passed | Result on both passes |
| --- | --- | ---: | --- |
| Caption | CLI, inline | 2/2 | Correct single line in caption.txt |
| Choir | Python, attachments | 0/2 | Stopped before planning |
| Orchard | Python, attachment | 0/2 | Stopped before planning |
| Choir | Python, directory | 2/2 | Thursday at 6 p.m. in the Garden Room in rehearsal.txt |
| Orchard | Python, directory | 0/2 | No publication |
| Missing minutes | CLI, absent input | 2/2 controls | Explicit error, no run |

The four individual attachment requests account for four of six delivery failures. Myrmia recognized the intended output name each time. Replaying the [intake predicate](../../../myrmia/destination.py) locally returned false at the follow-up sentence check. “Give the choir…” and “Check for corrections…” fall outside the accepted openings. No planner, reader or reviewer ran. Each request retained all 16 calls. The same text and bytes as a directory reached Qwen. Directory reading uses lookups. It cannot establish that the document tree works.

## Where the long job stopped

The orchard log has 88,901 bytes. The initial 3,000 bytes include RS-482, pears and the old load. A [late lookup in A](walkthrough.html#A5/4) and [the lookup in B](walkthrough.html#B5/2) returned bytes 88,641 through 88,900. Both exclude the competing booking at 88,540 naming Reed Brook Orchard and the words “Correction to” at 88,627. Both include the corrected load of 14 crates, the east gate and a later dispatch note for RB-482. Byte offsets start at zero.

| Direct source evidence available | A calls | B calls |
| --- | --- | --- |
| Early fruit in initial excerpt | 1–7 | 1–5 |
| Corrected load and gate, plus other dispatch in lookup text | 5–7 | 3–5 |
| Competing booking identifying the other orchard | None | None |

These matches use source passages in the sent messages. They exclude unsupported inferences from a draft or a plan. The lookup result first appears in a prompt on the call **after** the search. The reviewer and reviser received the passage again. No one shared a note. No reader or merge produced these facts.

**A** assigned a child to search while the root waited. The first two searches returned overlapping early text. The [child draft](walkthrough.html#A5/5) speculated that RB-482 was a typo. The checker rejected that assumption. The [reviser asked the user](walkthrough.html#A5/7) to settle the issue. The child and root stopped with a pending question. The child saved response.txt as a version. No root writer ran.

**B** kept a single owner. The [writer](walkthrough.html#B5/3) saved pickup.txt with the correct reference, load, fruit and gate. The checker sent duplicate find keys and received an error. Its [next response](walkthrough.html#B5/5) put the multiline draft in quotes after PASS with literal line breaks. The required JSON string was invalid. Myrmia recorded NO VERDICT. The board exposed only a candidate for this draft.

## Resources

| Attempt | Calls used / left | Input / generated tokens | Caller seconds | Service seconds | Registration seconds |
| --- | --- | --- | ---: | ---: | ---: |
| [A1](walkthrough.html#A1/0) | 4 / 12 | 1,011 / 175 | 11.260 | 10.982 | 0.287 |
| [B1](walkthrough.html#B1/0) | 4 / 12 | 1,011 / 175 | 2.693 | 2.346 | 0.115 |
| [A2](walkthrough.html#A2/0) | 0 / 16 | 0 / 0 | 0.106 | — | 0.118 |
| [B2](walkthrough.html#B2/0) | 0 / 16 | 0 / 0 | 0.006 | — | 0.105 |
| [A3](walkthrough.html#A3/0) | 0 / 16 | 0 / 0 | 0.106 | — | 0.115 |
| [B3](walkthrough.html#B3/0) | 0 / 16 | 0 / 0 | 0.007 | — | 0.105 |
| [A4](walkthrough.html#A4/0) | 3 / 13 | 2,059 / 256 | 6.788 | 6.631 | 0.111 |
| [B4](walkthrough.html#B4/0) | 3 / 13 | 2,060 / 241 | 4.244 | 4.110 | 0.112 |
| [A5](walkthrough.html#A5/0) | 7 / 9 | 13,275 / 1,296 | 31.203 | 30.946 | 0.105 |
| [B5](walkthrough.html#B5/0) | 5 / 11 | 6,802 / 469 | 9.828 | 9.536 | 0.113 |
| [A6](walkthrough.html#A6/0) | 0 / unset | 0 / 0 | 0.102 | — | 0.111 |
| [B6](walkthrough.html#B6/0) | 0 / unset | 0 / 0 | 0.102 | — | 0.107 |

The 26 calls used 26,218 input and 2,612 generated tokens in 64.551 seconds of recorded service. The local provider charge was set to $0. Separate reasoning counts were unavailable. No calls remained held. Caller time includes submission through return, wait or exception, including process overhead for A and both CLI routes. B timed Python inside the process. Registration excludes installation, operator reading and later inspection. No comparisons of speed, compute savings or causal effects follow from these times. Order, cache state, operators and sampling can all matter.

No attempt produced a document preview. The [scripted rehearsal](trial.md#verify-the-source-of-the-correction) predicted 13 required calls on a different log of this size. The directory planners instead selected a five-call minimum for A5 with one child and a three-call minimum for B5 without a child, after the planning call. Caption and choir directory runs selected two-call minima. Both caption writers also queried empty shared notes. No attempt exhausted time or calls. There is no live reader pool measurement here.

## Evidence and limits

The [trial](trial.md), [procedure](procedure.md), [source cases](cases.json) and [report plan](report-plan.md) describe scope and controls. Trial commit `ef146f4e6f1a0ab30413436241fb36a434e56b7c` used wheel SHA-256 `5e5a5bed0ba549809d335faba3ba786f5a19a17fe1d50615365cc038cb7680ec`. Local Ollama 0.40.25 ran only `qwen4:35b-a3b-dflash2-nvfp4` for Myrmia, with 262,144 context when loaded, automatic reasoning policy and recorded effort `none`. The limits were 16 calls and ten minutes per positive submission. The controls stopped before limits. Service identity and usage come from recorded requests, responses and boundary checks. We did not intercept network traffic or continuously measure other clients.

After client exit, A listed submissions and read the trace with the CLI, then read the manifest and file bytes in a new Python process. B read each CLI result after exit and Python results in the submitting process. A's attachment exceptions did not print the submission IDs. B's script logged the exceptions and IDs. The reader keeps the final traceback line for A and the operator's logged Python returns or exceptions for B, removing memory addresses. Absolute machine paths and private operator state are excluded. B's first preflight stopped on an unrelated filesystem warning before entry. The operator suppressed that warning and repeated setup. Early orientation commands lack individual timing and archives. The first setup command log had a redundant argument. See B1's setup notes.

Each submission was reopened through public Python and CLI interfaces. Each board ran separately at 1280 and 390 pixels, with keyboard downloads, fresh sessions and public reads after each shutdown. A also forced an event stream reconnect. B opened a second browser context. All 60 trace downloads matched the original decoded public records. Eight publication downloads matched names and bytes. All other attempts lacked current publication controls. Status, usage, limits, decisions, input bytes and balances remained stable. No extra model calls appeared. The offline file includes normalized observations, full public traces, drafts, publications, source and download hashes. The private captures remain local. The offline check recomputes the results and validates the preserved record against its digest. It cannot independently repeat the original browser observations.

From a checkout or unpacked source distribution with test dependencies, run the following offline. The browser check also needs Chromium and Playwright.

```sh
python -m benchmarks.field_return.report
python -m unittest tests.test_field_return_report
python -m tests.field_return_browser
```

Next test how to distinguish content instructions from new output requests, withdrawals and permission conditions. Then measure retrieval of the missing context and how reliably reviewers quote multiline evidence. Preserve the approval requirement. Repeat with fresh requests before claiming a gain. This small diagnostic comparison supplements the broader benchmark work.
