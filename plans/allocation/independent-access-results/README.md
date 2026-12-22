# How many programs did the theatre order?

**Direct gave an incorrect answer. Myrmia never got to try.** Direct searched the same part of the log three times, missed the correction and returned a malformed file listing. The Myrmia assignment stopped at the port check before a server or caller started. We have one scored answer, zero paired comparisons and no evidence of access parity. The paper pilot remains closed.

[Explore the eight steps](walkthrough.html) · [Original prompt](inputs/question.txt) · [Full log](inputs/log.txt) · [Separate scoring key](key/answer.json) · [Protocol](../independent-access.md)

> How many copies of the Willow Street Theatre winter program were ordered in the end? Please include both dates and what the original order and the correction each said.

The correct answer is **850 copies**. Ana Ruiz ordered 650 on October 2, 2026 and corrected the order to 850 on November 30. Here is the complete text Direct returned, including the extra brace.

```text
{"count":0,"files":[[0,"log.txt",9622,"text"]],"next":null,"samples":[]}}
```

Open the HTML locally. Select a step to inspect its ordered messages, full tokenizer input, model reply, operation, settings and timings. Turn off commentary to read only the records and labels. The download includes both opening proposals, Myrmia's opening events and balance, all five live exchanges, Direct’s return and Myrmia’s startup error, original source and grading material. Use Tab and Enter for navigation.

## Who supplied what

This is a local Llama 3.2 3B file-access diagnostic, separate from the Qwen4 user trials and published benchmarks. A fresh author received this instruction and [the original brief](author.md).

> Read and execute the independent author assignment in .benchmarks/compact-access/independent1/author.md. Follow it exactly, including the final reporting limit. Your only inputs are this message and that brief.

No additional clarification or edited fixture. Independent readers checked the log before eligibility. The only registered inputs were the exact question, including its final newline, and log.txt. The key stayed separate. The [input hashes](../independent-inputs.json) precede capture. No messages, tool choices or answers came from the graders. The control sets the output ceiling and temperature. We made no correction, restart or second attempt.

At candidate `8bdc6b6`, the ordinary `Client.ask` path produced the planner prompt. The observer intercepted it before generation. Direct received its own system instruction from direct.txt. The first user message on each path begins with the question, then the same compact guide and identical 316-byte preview of the 9,622-byte log. Myrmia inserts two separator newlines and Direct one. The service added a December 22, 2026 header. Only the opening check saw both paths. It measured each request twice and checked it independently, cancelled both before inference and returned all 16 Client calls to the available balance. The later Direct request matched its frozen opening. The [scripted comparison](../compact-access-results/README.md) could retrieve both records on a different log when given operations and replies. This model chose its own operations and never reached the later record.

## What reached the answer

All intervals use zero-based UTF-8 bytes with the upper bound excluded. Every live call retained the preview, one guide example, all earlier assistant commands and their complete wrapped results. Thus calls 1–5 contained one through five command strings respectively. There were no missing-range reminders, no-call hints, dropped messages, shortened tool pages in history, scratchpad operations or child handoffs. Only the initial prefix and returned pages were visible. No model checker or repair ran.

| Call | Literal search or result | Returned range or status | Measured input | Reserved | Reported input | Generated | Dispatch seconds |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | copies | [34,1058) | 341 | 982 | 342 | 13 | 2.712 |
| 2 | ordered | [22,1046) | 663 | 1,304 | 664 | 13 | 5.377 |
| 3 | 650 | [30,1054) | 981 | 1,622 | 982 | 13 | 12.866 |
| 4 | correction | Valid search, no match | 1,302 | 1,943 | 1,303 | 14 | 9.911 |
| 5 | File listing | No further operation | 1,345 | 1,986 | 1,346 | 28 | 11.310 |
| Total | Four operations | 1,036 distinct read bytes | 4,632 | 7,837 | 4,637 | 81 | 42.175 |

Two fresh graders independently inspected the original question, source, key, final answer, all messages and tool results, wire receipts, timing and usage. They agreed on every finding.

* The original record [0,85) was visible in the preview. The three returned pages totaled 3,072 bytes with union [22,1058). Relative to earlier reads the pages added 1,024, 12 and zero distinct bytes. Including the preview, the first added 742 unseen bytes and the others added none. The model never saw [1058,9622). Reads lacked the first 22 bytes including the original date and actor. The answer supplied neither October 2 nor the original order of 650.
* The correction [9508,9621) was absent from every view. The source says “corrected”. The search for “correction” returned `found:false`. The reply omitted November 30, the correction to 850 and the final quantity. The answer-producing call lacked both full records via reads. A valid miss does not test recovery after an invalid operation. Neither path demonstrated that behavior.
* Myrmia has **no live score**. No live request, run, role, response, tool, verifier or ledger exists for that assignment. The zero-inference preview gives no evidence of how the planner would have responded.

## Dispatch and resources

The pinned CPU server used one slot, a 4,096-token window and no prompt caching. Each arm had 600 seconds including startup, 16 calls and 65,536 tokens. Direct allowed 120 seconds per send. All seven proposals allowed 1,800 generated tokens under the 257-token caller margin. The control set 512, temperature zero and nonstreaming. Reservations equal measured input plus 512, a 128-token guard and one leading token. The server counted that extra input token on every live call. Model time includes repeated history.

| Stage | Proposed / guard admissions | Reserved | Chat POST / launch / release | Replies / validated usage | Cached / unverified tokens | Elapsed |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| Myrmia opening | 1 / 1 | 1,155 | 0 / 0 / 0 | 0 / 0 | No usage / 0 | 0.008 s dispatch |
| Direct opening | 1 / 1 | 982 | 0 / 0 / 0 | 0 / 0 | No usage / 0 | 0.010 s dispatch |
| Direct live | 5 / 5 | 7,837 | 5 / 5 / 5 | 5 / 5 | 0 / 0 | 44.943 s wall |
| Myrmia live | 0 / 0 | 0 | 0 / 0 / 0 | 0 / 0 | No usage / 0 | 0.005 s wall |

The two openings shared a 3.807-second service check, with 514 and 341 measured input tokens, eight and seven caller metadata requests (0.060 and 0.045 seconds), and nine startup and guard requests. One Myrmia send intent matched one cancellation. The opening reservations were diagnostic only. Live Direct used 4,718 reported tokens, with 57,699 left after reservations. All five finish reasons were stop. No truncation or unresolved usage. Myrmia's live allowance went unused. All model charges were $0. Peak memory and disk use were unavailable. Startup free-space snapshots cannot establish peaks.

For Direct the 35 caller metadata operations took 0.185 seconds, the four recorded tool intervals 0.001591 seconds, and the five chat HTTP exchanges 42.135 seconds including 42.121 seconds of model evaluation. These intervals overlap with dispatch and wall time. Model review time was zero. Separate post-run grader times were unavailable.

## Why Myrmia stopped

Direct exited with status zero. About one second later the prelaunch bind raised `[Errno 48] Address already in use`. A subsequent inspection found closed connections in TIME_WAIT on that port and no listener. This suggests a cause without proving what occupied the port at bind time. In the [separate socket experiment](../independent-closure.md) 10 of 10 server-closed sockets initially blocked immediate reuse. A future handoff can wait up to 45 seconds within the original deadline after successful reconciliation. On a disposable port the new check observed 117 busy results and acquired it after 29.962 seconds. That test involved no model. We restored the ordinary guide in `fc9b3cc` and left the original failure intact.

## Verify without inference

Run `python3 -m benchmarks.spending.independent_report` from the repository or unpacked source distribution. To check the walkthrough download, run `python3 -m benchmarks.spending.independent_report --download willow-trace.json` with the saved file path. The verifier checks the public digest, original files, exact read intervals, retained history, call settings, costs in tokens, caller return and startup stop. The [private export instructions](../../../benchmarks/spending/README.md#independent-access-protocol) describe reproduction with the original recordings. The public record replaces the local model path with a labeled digest. Private raw logs, socket files, full metadata payloads, database, machine locations and token ID arrays stay local. Their checks occurred before export. The public replay verifies the recorded account, without independently proving a live service ran.
