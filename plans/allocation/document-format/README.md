# Check the requested JSON before sending a draft to review

[Plan](plan.md) · [Per-assignment observations](results.json) · [Live comparison](../live-planning/README.md)

**What did the writer actually deliver?** In the last live comparison the writer returned a bare tool object on three of four closed Myrmia assignments and fenced JSON on the fourth. The harness saved all four as drafts. Reviewers issued no usable verdict, and the callers got errors. Three to five calls remained. The new check catches all four formats offline. We have no live evidence yet that the writer can correct them or that the reviewer will assess a correction reliably.

## Follow an actual failure

On the machine with the private archives, open `.benchmarks/live-planning/walkthrough.html#0-A/0`. The opening screen shows the original question and paper. At each numbered call compare **Model** and **Node**, **Prompt, files and tools**, **Model response** and **What changed**, then choose **Next**. Open the exact messages to separate Myrmia's additions from the user's question. The reader shows recorded effects, with shared storage, node changes, artifacts and records listed separately. An offer of a tool, a request and a completed operation are different events.

At call 10, the writer replied with a tool-shaped object. It became a draft. At 11, a reviewer listed files. At 12, it answered the question. The caller got an error. None of these steps include the new local check. In new runs the board puts **Local JSON check · draft rejected** on the writer reply that failed. There is no reviewer call on that draft. If a repair runs, inspect the next writer prompt for the exact correction request and any retained material. The board and private reader work without rerunning the assignment. A [public example with real file writes](../../../docs/_static/walkthrough.html#theater/0) needs no paper archive.

## What the saved assignments tell us

We used the existing archive readers to verify the recorded hashes, then matched each saved root draft to its writer reply and the body supplied for review. We ran the production recognizer on the original goal. All 17 closed Myrmia assignments in the three series had a recognized instruction. One had no saved final candidate. Direct-model requests, interrupted assignments and unstarted work are outside the counts.

| Saved form | Drafts | Would reject | Rejected drafts with room by call count for a correction and review |
|---|---:|---:|---:|
| Conforming object | 6 | 0 | 0 |
| Markdown fences | 5 | 5 | 1 |
| Extra prose or other invalid text | 2 | 2 | 1 |
| Missing required keys | 3 | 3 | 3 |
| Total | 16 | 10 | 5 |

All six conforming drafts received no usable verdict. Among the other ten, three got FAIL and seven got no verdict. No caller received an answer. In every case with a draft, the last writer message and every review request contained the complete original goal and the same final child summary. We also verified that the 13 to 21 lines beginning with `paper.txt:` matched exactly within each assignment. That does not establish that the right passage survived summarization. The two visibility arrays in the results refer to the final writer send and all review sends, in that order. Call numbers start at one. The digest identifies the exact saved candidate.

The writer already had a review call held. Releasing it together with one spare call could cover a correction and a review. Five of ten rejected drafts had that spare call. This calculation ignores deadlines, repair limits and model behavior. We awarded no credit, changed no grades and kept the interrupted series closed.

## What changed for a new request

Only a new automatic text request that reaches a document tree with a root model review and a single ordinary response is eligible. Myrmia records a versioned requirement at intake. The final paragraph must be a standalone instruction such as `Return one JSON object with "station" and "days".` or `Return only a JSON array.` Use a blank line before the instruction. An introductory information question on one line, such as “Which station had the most observations?”, is allowed. Other lead-ins go to ordinary review. Additional punctuation, quoted text or constraint words can make Myrmia defer to the reviewer. This deliberately narrow grammar accepts up to 16 distinct double-quoted field names and selected simple descriptions. It skips competing wording it recognizes, optional keys, examples and complex schema descriptions. It cannot infer every possible ambiguity. Attachments, suggestions and tool replies never define the rule. Old submissions keep their behavior. New guidance disables the inferred format requirement. Explicit checks, named outputs, child summaries, direct responses, projects and pages keep their separate paths.

The check consumes no model call. It parses the whole saved answer, checks nesting, duplicate names, top-level type and required keys, and rejects surrounding prose or fences. The reviewer still judges the content, types, extra keys and correctness. An object containing a key like `read` can be legitimate data. The check never runs it. A matching reply still requires approval. The producer receipt, input selection, assignment, dependencies, guidance, review slot and saved bytes must agree at review and delivery. The same bytes are used after restart, including CRLF whitespace. These checks assume an intact local history.

A rejection releases the hold and records a failure together. Normal cost, time and retry limits still apply. Repairs use the original assignment and evidence, with the latest local feedback. Already supplied reads from consecutive local failures, the nearest preceding matching reviewer rejection and the last failed draft can be quoted as untrusted data if whole records fit. Myrmia records inclusion and omission in `format_context`. A change of assignment or worker prevents replay of those records. The reviewer has its own evidence selection. In a controlled lookup test the writer and its repair saw a unique line that the reviewer did not. In a separate pooled table test at 8,192 and 10,240 tokens all three received the relevant row. A correction is no guarantee of independent verification.

## Reproduce

Run these offline controls in the project environment. Only the model transport and service metadata are simulated for the document tests.

```sh
MYRMIA_OPENJEV=off python -m unittest tests.test_document_format
python -m tests.walkthrough_browser
```

With nine scripted summaries and eleven calls, the previous client at 187d735 published all four control drafts when the mock reviewer quoted two substrings from each. The new client issued ten calls for each of the three malformed drafts and delivered nothing. The valid object used eleven calls and passed. At twelve calls a scripted correction and reviewer approval fit exactly in ordinary and pooled runs. These are harness tests. No new Qwen answers were generated.

With the original three private archives available, verify the comparison without contacting the model.

```sh
python -m benchmarks.long_papers.format_audit > /tmp/myrmia-format-audit.json
cmp /tmp/myrmia-format-audit.json plans/allocation/document-format/results.json
```

Next, test fresh requests under a separate protocol. Measure whether a writer uses the feedback, whether the reviewer sees supporting passages and reaches a justified decision, and whether the caller receives a supported answer within budget. Keep planning protection opt-in. Stage 1C and formal benchmark evaluation remain open.
