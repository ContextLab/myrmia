# Did a shared call pool help readers finish?

[Reviewed plan](../shared-pool.md) · [Allocation index](../README.md) · [Call measurements](observations.json)

**Keep the pool opt-in.** Scripted agents used it to finish a task that failed under fixed allowances. In the live comparison, both settings delivered zero of two answers. Both shared runs failed earlier, with thirteen calls still unused. Neither reached a second continuation on any reader. This trial cannot tell us whether borrowing would improve live results.

The next experiment should separate the reader’s summary from requests for tools. Show the model exactly how to return plain text and how to request one operation. Check whether it can distinguish a missing row in its passage from a missing row in the file. Keep the same ledger, model and delivery criteria. Measure how often readers return usable summaries and how many complete answers reach the user. A reviewer’s ability to quote an answer literally also needs its own check.

## What changed

The Python option `shared_pool=True` lets a linked OpenAI-compatible worker request another workspace or document lookup from the run’s remaining balance. See the [usage guide](../../../docs/prompt.md#share-optional-calls-across-agents). There is no new budget. A send can use only what is left after outstanding calls, required reads, writes and checks. Two spare calls can buy a repair and a fresh review. They can also fund a blocked reader. The harness warns about the tradeoff without guaranteeing a repair.

A proposal in the trace records an intended use. A follow-up send with `pool_parent` records the actual continuation. For this trial every counted send also needs a matching receipt. The comparison counts continuations within an attempt. A second one for a reader or merge, or a fourth for another document role, exceeds the former per-node allowance. Planning is counted separately.

## Controlled checks

The same scripted inventory request ran with planning disabled and fifteen calls. The default stopped after the first reader’s second request, with two calls spent. The pool allowed both a directory listing and a file read. It completed in fifteen calls including a rejected answer, repair and independent recheck. In a second comparison with automatic planning and sixteen calls, the output type was unresolved. Both settings accepted the same scripted plan and left fifteen execution calls. The default stopped after three calls and the pool completed in sixteen. These checks demonstrate allocation under fixed replies. Only the live runs below measure decisions by Qwen.

Other scripted cases include a merge using two continuations, a writer using four, a reader still unable to finish, unchanged results, a mixed lookup history, shared notes, required reads, small-window verification and a page planner yielding to the writer. Two agents saw one remaining affordable call. Exactly one claimed it. Cancelling that unsent turn restored the balance for the other agent.

## Live protocol

Two independent authors provided synthetic requests, attachments and separate grading keys. Each request ran once per setting on revision `339e720`. Roster ran A then B. Catalog ran B then A. Each used fresh Client state, automatic planning, one local Qwen4-35B A3B DFlash2 NVFP4 model on Ollama, a measured 262,144-token window, one slot, sixteen calls and ten minutes. A used the defaults. B added only `shared_pool=True`. The setting changes several behaviors together, including planner eligibility checks, prompt guidance, command validation and access to spare calls. Sampling and shared server state can also differ.

The launcher recorded the first return or exception before opening any trace. No follow-up, manual repair, replacement task or rerun was allowed. The grading keys never entered Myrmia. Independent graders saw the original request, files, key and shuffled outcomes without timings or settings. A separate reviewer examined the internal work.

## First outcomes

All four public calls raised `PromptError`. The graders received no staffing decisions or proof corrections.

| Request | Setting | Planning calls | Total sends | Calls left | Input tokens | Generated tokens | Seconds | Stop |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Roster | A | 5 | 16 | 0 | 43,895 | 4,083 | 93.08 | Nonliteral approval quote |
| Roster | B | 1 | 3 | 13 | 18,846 | 586 | 12.35 | Two bare note objects |
| Catalog | B | 1 | 3 | 13 | 15,612 | 420 | 18.23 | Two bare note objects |
| Catalog | A | 1 | 9 | 7 | 29,491 | 1,719 | 45.89 | Reader exhausted its single continuation |

Each pair had identical user input, files, requirements, selected model settings and preview. Neither used an external router. The preview required six sections, three merges, a writer and a checker. B activated the three-call draft ceiling in both cases. The only initial payload difference in each pair was an added line telling the planner that three optional calls were available and to use them only for missing evidence. Both B planners finished on the first call. Neither reached the limit. The two catalog first-reader messages differed only by a similar line reporting four optional calls. For roster, A had no spare at execution and B also displayed the available tools. The different planning histories and prompts preclude attributing any time saving to the pool.

### Roster

A spent four planning lookups on two of the four volunteers. Its fifth answer included prose after the draft and Myrmia recorded no usable draft fields. Execution covered all 35,196 source bytes in section prompts. Two readers incorrectly generalized absence from a passage to the entire file. Adjacent readers and merges recovered both rows. The writer correctly confirmed two shifts, applied Friday’s earlier arrival, and identified a 30-minute shortfall and a pending orientation. The checker voted PASS but its first quote added bold markers around a table row. No call remained for recovery. The internal candidate earned no delivery credit.

B left four spare calls and sent the first 11,992 bytes of the sign-up file to a reader. The reader found three volunteers but claimed the fourth was missing from the file. It enclosed its response in a bare JSON note object twice, even after corrective feedback. No shared note was written. The run stopped with three optional calls and ten required calls still in the last send balance.

### Catalog

B stopped in the same way after its first 11,975 calendar bytes. The reader missed an event outside its passage and the second response claimed no other attachments existed. It never compared the proof, admission rules or late venue change.

A accepted two note-shaped summaries as digest text. The second calendar reader saw a listing of all four files, then incorrectly reported that three had never been supplied. The merge recovered all four events but repeated that error and suggested the owner provide the other files. Both settings confused the limits of a single passage with the availability of attachments. Three separate readers each used a single continuation, once after a listing and twice after parsing errors. The last reader mixed a tool command and useful prose, received an error, then mixed another command with prose. One optional call remained in the last send balance, but this reader had already used its allowance. Section prompts covered 26,378 of 35,342 bytes. The run stopped before reading the admission rules and editor’s correction as dedicated passages.

### Accounting and limits

All 31 payloads contained the original question and had matching model receipts, normal stop reasons and reconciled balances. No deadline or generation cutoff appeared. The two B continuations paid for format correction. Neither retrieved another page. Of the input tokens shown, the service reported 11,374, 16,807, 7,008 and 10,978 cached tokens respectively in table order. The model’s usage reports did not separate reasoning tokens. Local estimated charges were $0. Shorter failed runs used less time and produced no answer. Byte counts refer to the union of exact section ranges, excluding planner previews and supplementary excerpts.

## Verification

The third independent implementation review round found no outstanding material issues. Run `python -m unittest tests.test_shared_pool tests.test_tree_planning tests.test_project_inputs tests.test_webplan` for the focused public and ledger fixtures. The broader suite passed 467 tests plus a separate unresolved-output comparison. Formatting, lint, strict documentation and isolated wheel and source installation checks passed.

The private walkthrough preserves the original questions, files, model messages, public replies, tool events, balances and exceptions. Commentary was added afterward. At 390 and 1,300 pixels wide, a browser test compared the displayed request, attachments, every sent message, first outcomes and downloaded traces with the captures. The tracked measurements include source, grading-key and receipt hashes. These checks cover two synthetic requests and cannot establish a general success rate. Stage 1 remains open.
