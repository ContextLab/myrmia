# Can the first planner call identify the files to deliver?

**Neither approach qualified.** Myrmia recognized the complete ordered list at intake for 15 of 24 requests. Applying its filename parser to the ordinary plan scored 19. Asking the same model for an explicit list with supporting quotes scored 21. The minimum was 22, with additional requirements for preserving good decisions and faithful plans. This test ended at planning. No worker received a plan, no user file was created and no runtime setting changed.

## See the actual exchange

Open the [seed swap](walkthrough.html#a03/0) locally in a browser. Read the user request and open both attachments. Use **Next** to follow the two independent calls in the order recorded. **Exact prompt** opens both model messages. **Model response** shows the original text. **What changed** separates the study's interpretation from effects on notes, nodes and files. **Comparison** shows the expected names and review judgments. **Save record** downloads the evidence for all cases.

* [Ordinary seed swap plan](walkthrough.html#a03/1) names both files, but the parser extracts neither. [The explicit field](walkthrough.html#a03/2) captures both. Reviewers still flagged the plan for reopening whether to add a crop column when the user already specified the headings.
* [Prepaid fruit boxes](walkthrough.html#b08/1) shows a gain both reviewers accepted. The parser found only pack.csv. The explicit field also identified Saturday Pickup.md. The model suggested subtasks. The study ran none of them.
* [Repair fair](walkthrough.html#a08/1) shows a note followed by a draft. Nothing went to shared storage. [Bike deliveries](walkthrough.html#b04/2) added a question after a fenced draft. [Bat detectors](walkthrough.html#b07/1) added an answer after the draft. All three replies ended normally but violated the single-object requirement. No retries or manual repairs. On later inspection, the bike plan also checked for exactly two stops, omitting the confirmed 09:00 Mill Wharf stop. Enforcing one object would still leave this content error.
* [Market closing](walkthrough.html#a12/1) got the empty list right. The check says to sum every task duration. The source says boxing and counting run concurrently. My calculation uses the longer of 25 and 15 minutes, then adds 20, 15 and a ten-minute cushion. That makes 70 minutes and a 6:50 pm stop. That is my calculation. [A](walkthrough.html#a12/2) also worked out 6:50 pm in its instructions and check, despite the instruction to leave solving to a worker. No answer was delivered.

For a complete application run, [follow the lunch request](../single-return/walkthrough.html#A2/0). It shows what happened when a planner named a file on a route already set up for a text answer. The earlier delivery test [delivered zero of eight requested files](../single-return/results.md) across its settings.

## What ran

Two independent authors supplied [community requests](questions/a.json) and [business and field requests](questions/b.json). Two independent readers matched the [first](a-key.json) and [second](b-key.json) answer keys on all 24 requests. The [design](README.md) and [input hashes](hashes.json) preceded the calls. The cases include small full attachments and inline information. Both authors chose Café Hours.txt for different tasks. These are custom diagnostics with limited diversity, outside the published benchmark suite.

At revision `fa127825cce91ef4e17adb3f2d66701b270d7760` the study captured the first outgoing Client request using a local service fixture for metadata. It checked two previous requests against their recorded bodies. All 24 new requests reached the planner. No intake stops, direct routes or grouped lists imposed by the system. Every attachment reached the user message in full.

A separate runner sent both versions to local `qwen4:35b-a3b-dflash2-nvfp4` through Ollama 0.40.25. A used the original request. B appended [one instruction](../../../benchmarks/work_order/protocol.py) to the system message. The user message stayed identical. Neither received the other's response. The study requested `reasoning_effort=none`, temperature zero and a maximum of 1,800 generated tokens per call. No reply included a separate reasoning field. Only the first planner responses were live. This captures no evidence about later reads, collaboration, verification, publication or recovery.

## Exact ordered lists

A uses the existing parser on the ordinary instructions and check. This measures what the parser extracted, even if the model mentioned more names. B uses the proposed new_files entries with literal quotes checked against the original request. Invalid decisions earn no credit even when the expected list is empty.

| Requests | Count | Intake | A · prose | B · explicit |
| --- | ---: | ---: | ---: | ---: |
| All | 24 | 15 | 19 | 21 |
| First author | 12 | 6 | 10 | 11 |
| Second author | 12 | 9 | 9 | 10 |
| Attached | 12 | 7 | 10 | 10 |
| Inline | 12 | 8 | 9 | 11 |
| No new file | 12 | 11 | 12 | 11 |
| One file | 8 | 4 | 7 | 8 |
| Two files | 4 | 0 | 0 | 2 |
| A sent first | 12 | 5 | 9 | 11 |
| B sent first | 12 | 10 | 10 | 10 |
| Both plans parse | 21 | 14 | 18 | 21 |

The last row is conditional. All 24 count toward qualification. Intake had one extra name (shifts.csv) and ten missing paths. A and B had zero extra names, eight and four missing paths respectively, and no ordering errors. Missing counts include expected paths on invalid replies. **All eight names the parser missed in A appeared verbatim in both the instructions and the check.** In these five requests, the failure was extracting the names. Their presence alone does not show the model understood the required action.

* A gained a05, a06, a09, a11 and b12 over intake and lost b09. Four gains were requests for new files, one inline and three attached. It lost three individual paths intake recognized. All A replies parsed.
* B gained a03, a05, a06, a09, a11, b08 and b12 over intake and lost b07. Six gains were requests for new files, two inline and four attached. It lost two individual paths intake recognized. Three B replies failed to parse.
* B gained a03, b08 and b09 over A and lost b07. The small advantage occurred in the A-first group, which had fewer correct intake decisions. The order alternated across different requests. These observations cannot separate order, caching and task difficulty.

Both missed the overall threshold, the minimum of 11 per author and the requirement to preserve every correct path and exact decision at intake. B also failed the all-valid and no-file requirements.

## Independent review

Two fresh review agents first saw 45 shuffled valid plans with labels, condition, field and scores withheld. Then they assessed the proposals separately. Both raised the same concerns. The votes are judgments about instructions and support. They do not measure whether a worker would actually fail.

| Review | A · cases flagged by both | B · cases flagged by both |
| --- | --- | --- |
| Plan | b04, b01, a05, a03, a02 | a12, b09, a03 |
| Extracted or proposed list | b04, a08, a03, b09, a02, b08 | b09 |

For example, [the trip checklist](walkthrough.html#b09/1) proposes spring.md but asks for a response suitable for that file. The user asked to create it. A correct filename alone cannot resolve that contradiction. Review required unanimous approval of every applicable plan and proposal. Neither passed.

## Local resources

| Condition | Input tokens | Reported cached input | Generated tokens | Sum of request seconds |
| --- | ---: | ---: | ---: | ---: |
| A | 11,738 | 5,480 | 4,515 | 75.249 |
| B | 16,010 | 9,057 | 5,415 | 83.167 |

The study took 195.850 seconds including a model preload without a chat prompt and resource checks. Each condition used 24 calls. All reported cache usage. B used 4,272 more input tokens and 900 more generated tokens. Its calls took about 7.92 more seconds in aggregate. No paid inference. Cache counts do not establish compute savings.

## Recheck without a model

Run from the repository root with assertions enabled. The first command reconstructs the Client inputs offline, checks the recorded request bodies and usage, and recomputes the scores, votes and decision. The browser check needs Playwright and Chromium.

```sh
python -m benchmarks.work_order.report --recapture
python -m unittest tests.test_work_order tests.test_work_order_report
python -m tests.work_order_browser
```

Keep these cases closed. Before testing integration, investigate whether the service can enforce a single response structure while preserving legitimate note and read commands. A separate test needs fresh cases and controls for plan fidelity, including parallel work and actual creation versus chat. The outstanding delivery test still requires end-to-end files, contents and recovery. No promotion or allocation change follows from this result.
