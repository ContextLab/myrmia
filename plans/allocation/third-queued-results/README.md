# The print shop got neither file

Open the [interactive recording](walkthrough.html) locally. The first screen shows the [exact request](case/request.txt) and [paper.csv](case/project/paper.csv). Follow the 16 calls, then inspect the first failure and reopened result. Optional commentary is off at first. The page includes 94 submission events and 32 history entries. Internal identifiers are abbreviated and the observer traceback omits the checkout prefix. Model requests, replies and workspace results are unchanged.

**The intended medium verification never ran.** The [trial](../ollama-file-review.md) used e14eb21e23af62a4a8dfbd7b0ce2fc2befc75909. The independent author supplied the request, file and [key](case/key.json) before launch. After an empty model load the observer registered one local worker with medium enabled for grouped checks. It submitted the request and project alone, waited and reopened the result. No person supplied a prompt to a node, answered a question, repaired a file or restarted the attempt.

## Where the work went

| Calls | Events | Input tokens | Generated | What happened |
| --- | --- | ---: | ---: | --- |
| Before planning | 1–11 | — | — | Intake registered only order.csv. It missed “Write a short note for the shop manager in handoff.md.” |
| 1 | 12–19 | 1,088 | 272 | The planner described both files, the correct calculation and no children. Myrmia discarded a suggestion as incompatible with the text route. The assignment had empty instructions. |
| 2 | 22–25 | 904 | 12 | Myrmia promised to save the response as order.csv. The writer reread the whole source despite already having it. |
| 3 | 27–29 | 1,282 | 180 | Myrmia saved the reply including a literal write command after the table. |
| 4–16 | 32–94 | 42,906 | 4,056 | The single-file checker repeated two write requests in one message 13 times. The first 12 exchanges returned the same JSON parsing error at the second object. The last reply ignored the instruction to finish. No further operation could run. |

The original 411 bytes of input were present inside every request. All 16 replies matched the local Qwen4 35B worker. Each request set reasoning effort to none, including the 13 ordinary checks. The observer's grouped-route assertion failed after recording both snapshots. Its remaining checks did not run. Independent inspection confirmed that traces, histories, submissions, results, usage and file inventories matched byte for byte across reopening. The initial and reopened current file sets and the grading folder were empty.

The submit call took 5.477 seconds. Waiting took another 39.165 seconds. The first failure came after 44.643 seconds with “verifier failed: No spare project calls”. The 600-second deadline had time left. Recorded service took 44.329 seconds and queue time 0.142 seconds. The ledger shows 46,180 input tokens including 42,132 cached, 4,520 generated, unknown separate reasoning counts and $0 in model charges. All 16 calls had matching usage and no ledger discrepancies.

## Independent grades

Both graders inspected the empty delivery first and failed it. They then inspected the internal calls and the partial candidate. None of the six expected data rows matched. LINEN and PEARL were missing. MOSS had enough paper but appeared on the order. IVORY, SLATE, BIRCH and CORAL had incorrect shortfalls. The proposed note in the checker replies got the two late deliveries right but reported 10 packs for $174.35. The correct order needs eight packs for $163.65, leaving $16.35. No note was saved.

This was an unsuccessful development task. It shows that receiving all the data and even describing the calculation correctly did not produce a correct order. It cannot estimate the value of extra reasoning. Preserve this attempt and use a fresh case for any new trial.
