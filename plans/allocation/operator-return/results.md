# Can an ordinary queued request use the document tree and deliver a named file?

**Yes for a direct order in scripted tests.** The previous version rejected both lengths before the first call. For open-ended wording the name was assigned on just one of five positive controls. The tests exercise real intake, scheduling, prompts, decisions, verification, saved files and recovery, with a local stand-in for model replies. They do not measure Qwen's quality or establish Stage 1C. See the [plan and baseline](README.md).

## Reproduce

In a clean checkout or extracted source distribution use Python 3.12 and the project test dependencies. From the top level run

```sh
MYRMIA_OPENJEV=off python -m unittest tests.test_attachment_order
```

Use an isolated state directory and home for tests. The [test source](../../../tests/test_attachment_order.py) contains the inputs and replies. The commands in the [CLI](../../../docs/cli.md#save-one-text-file) and [Python](../../../docs/python.md#save-one-text-file) guides use a real configured worker and may produce different outcomes.

## What changed

The queued document path required a chat answer even when Myrmia had already recognized a named file. Now the name can reach the existing preview and root assignment after a direct instruction. Restrict the new route to a single new text basename from the user. A check cannot add the name. Stop recognized conflicts before calling a router. Use the normal checker even with the optional medium-files setting. Leave the project directory, grouped outputs, blocking answers and Job interfaces alone.

| Scripted request with paint.txt | Calls available | Calls spent | Result |
| --- | ---: | ---: | --- |
| Short, queued | 2 / 48 | 2 / 3 | result.txt |
| Long, queued | 16 / 48 | 16 / 17 | result.txt |
| Short / long, Job at minimum | 2 / 16 | 2 / 16 | result.txt |
| Short / long, ordinary question | 48 | 3 / 17 | response.txt |

The first three rows ask “Write result.txt with the color from paint.txt.” The last asks “Give the color from paint.txt.” Each output contained exactly the four bytes `blue`. At the minimum there is no optional plan. The extra call in the larger allowance is the planner. Long input used 11 section readers and three merges before writing and checking. A CLI request with an absent file stopped before inference. The successful CLI control used a CRLF source changed on disk after submission. The reopened client recovered the original CRLF and the published bytes `blue`. A failed check left nothing published. A corrected version with a passing recheck was published.

## Follow a correction

“Write result.txt with the final color. Use only paint.txt and notice.txt.” The paint record says blue at first and corrects this to amber-728 after 120,000 filler characters. The notice says to use the last correction. The separately attached bad.txt contains pink-313.

* At 17 calls Myrmia stopped before planning. At 18 calls it used 12 readers, four merges, a writer and a checker. With 20 and the opt-in shared pool it reserved room for a correction and recheck and finished with two spare.
* With 24 calls the planner saw an initial sample without the correction. Its proposed child could use only paint.txt. Myrmia discarded the split because a common digest would also expose notice.txt. It retained the original selection and spent 19 calls. The correction reached one reader, three merges in succession, the writer and the source evidence section of the checker. The paged variant also spent 19 calls, with 14 readers and two merges.
* Separate runs requested the excluded input from the planner, reader, merge, writer and checker. Inspect the actual message lists for the refusal. Each additional attempted read spent one further call. The excluded value never reached those prompts.
* The scripted transport echoes the correction whenever present, otherwise blue. A passing result here shows information flow. The script does not independently reason about which statement to trust.

## Wording and remaining limits

In the [12 independent practice requests](wording.json), the scripted worker asked a question to expose its assignment. No files were delivered in this exercise.

| Requests in source order | What happened |
| --- | --- |
| 1, 3, 4 | Missed requested names. Assigned response.txt. |
| 2 | Unsupported leading ./ in the path. Stopped. |
| 5 | Assigned tuesday_am.txt. |
| 6, 9, 10, 11 | Generic response assigned. |
| 7, 8, 12 | Stopped on a path, deferral or hypothetical. |

The prior version assigned zero of the five requested names. Neither version assigned a specific new name to the other seven requests. This measures the chosen name only. A stopped request may still owe the user an answer. Direct phrasing can also be rejected, including questions, longer introductions and unsupported follow-up clauses. Scope checks are conservative language heuristics. Inspect the manifest. [Independent recovery](../recovery.md) and fresh live grading remain open. No model, cost, throughput or published benchmark improvement is claimed.

## Verification failures caught during review

The scripted checker got a multi-line answer and replied PASS without a supporting quotation. That did not publish a file. A separate contradiction did publish before the fix. A message marked as refused still carried plausible text. This happened with both a writer reply and a checker approval. The OpenAI-compatible adapter now rejects explicit nonempty refusal fields on the response, selected choice or message before using the returned text. The trace flags the refusal without adding its reason. Both refused cases now stop, without an artifact or an outstanding reservation. This adapter correction also applies outside document runs. It cannot detect a refusal written only in prose.

Three older regression tests also failed on an isolated copy of 34710e8. A simulated wrong-name save now forwards the fallback option to the real saver. Two checker tests now start with incorrect CSV so the checker actually runs. The original mixed command remains a separate rejection test. No checker assertion was relaxed.

The underlying name and edit parser can still interpret a source called update.txt as an edit, depending on word order. In a scripted control “Use only paint.txt and update.txt.” triggered this stop. The attachment route does not override an edit recorded at intake.
