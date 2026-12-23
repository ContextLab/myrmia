# A reasoning marker stopped the interpretation study

**No comparison score.** The local service returned a closing reasoning marker inside the answer on call 32 of 52 despite a request for reasoning effort `none`. The study driver rejected the whole answer and stopped. The public Myrmia adapter had a different check. A separate test with a synthetic placeholder showed that the adapter could save and pass on marked text. We corrected that path.

[Start at the user request](walkthrough.html#16/0) · [Inspect the stop](walkthrough.html#16/2) · [See an unsent case](walkthrough.html#17/0)

## What ran

We tested one interpretation problem after the [attachment study](../attachment-intent/README.md). Could the same model preserve the user's instructions more reliably when asked to identify effects, timing and evidence? The [design](plan.md), [scoring key](key.json), [review instructions](grading.md), system messages and schema were committed at 907a910 before inference. A fresh author had supplied the [garden requests and two text files](../attachment-intent/garden.json) for the earlier diagnostic. They are now development examples.

The harness generated two independent calls per request. A requested prose. B requested structured JSON with literal quotes. Both received the unchanged user goal, filenames and byte counts. Neither saw file contents, expected names, example answers or the other reply. The runner alternated order by request. On request 16 the structured call ran first. The user wanted one example of each format and a wait for their choice before writing. The second call, 16A, returned HTTP 200 and a normal service stop, but failed the driver's public-content check. We withheld the entire message. There was no retry.

These were isolated diagnostics. Ordinary planning can see source samples and use workspace operations. No public controller submission, node, review, shared note or file delivery was created by these calls. Each example's **Next** button follows the order recorded for that pair. The [walkthrough](walkthrough.html) separates source text available to the reader from the inventory sent to Qwen. It includes 31 checked public replies, one withheld receipt and ten unsent requests. The 31 transport checks do not measure answer quality.

## Accounting

| Observed quantity | Value |
| --- | ---: |
| Local setup | One empty load |
| Chat calls sent | 32 |
| Scheduled chat calls with no recorded send by this driver | 20 |
| Batch time until stop | 183.12 s |
| Sum of HTTP response intervals | 153.86 s |
| Input tokens reported | 8,544 |
| Completion tokens reported | 10,256 |
| Total tokens reported | 18,800 |
| Separate reasoning tokens | Unknown |

Ollama 0.40.25 served only `qwen4:35b-a3b-dflash2-nvfp4` in the observed snapshots. We used the pinned digest, a 262,144-token context, temperature zero, a 1,800-token output cap and serial dispatch. Usage includes 201 input and 805 completion tokens on 16A. That response took 9.27 seconds. The run stopped well below the time and token limits. An inline marker does not tell us how many tokens went to reasoning or why it appeared. No hosted inference or assessment by external graders took place. The result gives no evidence for changing resource allocation or choosing either prompt.

## What the audit established

The [complete-batch verifier](../../../benchmarks/name_trial.py) still refuses an interrupted batch. We kept the failed attempt in private storage. The [separate audit](../../../benchmarks/interpretation/stopped.py) checked the original clean registration, exact outgoing bytes and order, response hashes where available, service identities, usage, timing and rejection against those files. We took an inventory digest **after** the failure to detect drift while auditing. The final call lacks a completed reading timer, after-call snapshot and original response digest. The batch lacks a postflight and completion seal. These gaps remain visible. We did not extract an answer from the rejected content or fill in missing calls.

The [public record](interrupted.json) contains the full frozen schedule, including unsent payloads, and only the 32 observed receipts. The [summary](summary.json) counts dispatches independently of the schedule. The [stop plan](stop.md) superseded the proposed grading and presentation steps. The [original presentation plan](presentation.md) remains for context. No reviewer votes or condition rankings were produced. The record supports offline replay. It cannot independently authenticate the original server or reconstruct the private capture.

## What changed for users

At 907a910 the normal adapter's check covered a configurable GGUF path. The Ollama model name followed another path. With a harmless placeholder before a closing marker in a mock reply, the public Python client recorded the placeholder and sent it to review. A scripted approval led to an artifact. No private study content was used in this test.

After the correction the same example fails after one call, with no marked text in the trace, no call to a reviewer and no published file. The clean control still completes in two calls. [Regression tests](../../../tests/test_inline_reasoning.py) cover CLI and Python access, reopening, pending shared notes, required reads, checks, write tools and separate reasoning fields. A prior write can remain in the working directory when a later acknowledgement fails. The failed receipt cannot publish that work. The [board walkthrough](../../../docs/board.md#walk-through-a-submission) shows why a reply was withheld and preserves valid usage counts, including a reported zero for reasoning tokens. See [troubleshooting](../../../docs/troubleshooting.md#qwen-returned-an-inline-reasoning-marker) for the scope and limitations.

## Replay without inference

From a checkout or unpacked source archive with Python assertions enabled, run the following commands.

```sh
python -m unittest tests.test_interpretation tests.test_interpretation_report tests.test_inline_reasoning
python -m benchmarks.interpretation.report
python -m tests.interpretation_browser
```

The last check requires Playwright and Chromium. The report verifies the registered inputs, receipt order and public record digest. It regenerates the HTML and summary in memory and checks both against the stored files. Append `build` to write them. The browser test checks original prompts and inputs, all visible responses, the withheld response, named transitions, keyboard navigation and the unsent requests at widths of 390 and 1280 pixels without network access.

## Verification and limits

The focused regression run passed 459 tests. A separate group of 44 guide and historical study checks passed. We installed the wheel and source archive in separate Python 3.12 environments. Each passed 77 checks using the source archive’s tests and reproduced the stored summary byte for byte. Sphinx built the documentation with warnings treated as errors.

Offline Chromium followed all 32 recorded calls at both widths. We also checked the board with scripted events and followed the 165 calls in the [two public submission readers](../guided/README.md), including 23 file downloads at each width. The board tests cover a withheld receipt. The study was never retried through the corrected adapter. These tests establish what the software records and displays. They do not show an improvement in the number of correct deliveries.

The next evaluation needs an explicit rule for a settled, unusable response. Count the failed item, protect its contents and reserve the remaining work. Stop the whole batch on uncertain settlement, missing identity, unknown charges or loss of isolation. This requires a new protocol and review before fresh work. The original study stays stopped. Stage 1C, unassisted delivery, shared resource improvements and [published benchmarks](../../published-benchmarks.md) remain open.
