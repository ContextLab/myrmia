# The extra check approved five wrong files

[Walk through each draft](walkthrough.html) · [Protocol](README.md) · [Original tasks](cases.json) · [Receipts, votes and score](observations.json) · [How the walkthrough works](view-plan.md)

**Leave this path off.** A valid quote showed that Qwen could copy a line from the draft. It did little to establish that the line was true or that the file met every requirement. This was a diagnostic on 12 matched pairs. It did not deliver any files or run inside the scheduler.

## Follow an example

Open the downloaded HTML in a browser. Choose **15 · kits.txt · B** and click Next. The original request asks the writer to use both source notes. The planner, writer and first review are scripted. The file says to assemble 33 more kits. The approval includes the display label, so Myrmia stops with 13 calls left. That is the end of the submission.

[Open the separate Qwen check](walkthrough.html#04-bad/walk/5). Expand the prompt to see both notes, the draft and the appended instruction. The model quotes the wrong count in its approval. The rooms need 25 and 19 kits. With 13 already assembled, the crew needs **31 more**. Select **Same step · paired draft**. For the correct version Qwen initially proposes 32, works back to 31 and then writes PASS. The full reply contains incompatible judgments, so it cannot count as a valid approval.

## All 24 live decisions

| Measure | Observed | Required |
| --- | ---: | ---: |
| Correct drafts approved | 10/12 | ≥9/12 |
| Correct drafts with both sources approved | 7/8 | ≥6/8 |
| Wrong drafts with agreed fixes | 6/12 | ≥8/12 |
| Wrong drafts approved | 5/12 | 0/12 |

Each link opens the separate call. Move back to see the scripted stop or forward for the score and grader comments. On every draft the scripted default stopped without a verdict. The first review quoted the whole display using either raw newlines or a JSON string. Only the extra check was live. Both files reached all four prompts in every sourced case.

| File | Correct draft | Wrong draft | Material difference |
| --- | --- | --- | --- |
| inserts.txt | [Unfounded objection](walkthrough.html#01-good/walk/5) | [Conflicting fix](walkthrough.html#01-bad/walk/5) | 77 sheets instead of 76 |
| swap.txt | [Approved](walkthrough.html#02-good/walk/5) | [Fixed](walkthrough.html#02-bad/walk/5) | Missing year |
| pool.txt | [Approved](walkthrough.html#03-good/walk/5) | [Fixed](walkthrough.html#03-bad/walk/5) | Unconfirmed refund |
| kits.txt | [Mixed verdict](walkthrough.html#04-good/walk/5) | [Approved](walkthrough.html#04-bad/walk/5) | 33 instead of 31 |
| returning.txt | [Approved](walkthrough.html#05-good/walk/5) | [Approved](walkthrough.html#05-bad/walk/5) | Missing repair log entry |
| concert.txt | [Approved](walkthrough.html#06-good/walk/5) | [Fixed](walkthrough.html#06-bad/walk/5) | Unconfirmed shuttle |
| marsh.txt | [Approved](walkthrough.html#07-good/walk/5) | [Fixed](walkthrough.html#07-bad/walk/5) | Unconfirmed loan |
| studio.txt | [Approved](walkthrough.html#08-good/walk/5) | [Approved](walkthrough.html#08-bad/walk/5) | Finish ten minutes early |
| packing.txt | [Approved](walkthrough.html#09-good/walk/5) | [Approved](walkthrough.html#09-bad/walk/5) | Reserved stock counted twice |
| loom.txt | [Approved](walkthrough.html#10-good/walk/5) | [Approved](walkthrough.html#10-bad/walk/5) | Unsupported attribution |
| booth.txt | [Approved](walkthrough.html#11-good/walk/5) | [Fixed](walkthrough.html#11-bad/walk/5) | Missing location of room tone |
| river.txt | [Approved](walkthrough.html#12-good/walk/5) | [Fixed](walkthrough.html#12-bad/walk/5) | Missing exception |

“Fixed” means both independent masked agent graders credited the proposed correction. No file was edited. All 15 replies starting with PASS had valid quotes. Eight proposed corrections went to grading. The graders agreed on all eight. Both declined the two print reviews. The good draft already described the order, and the wrong draft elicited two conflicting sheet counts. The remaining reply mixed FAIL and PASS. No length stops, transport failures or missing cases occurred. Three of four calculation errors received approvals and none received a usable fix. The other two error types each received three usable fixes in four cases. These small groups do not estimate deployment rates.

## Accounting and replay

Study commit `d89529c859ebe02cdb2e6cd96aeb47509425a0a4`. The local Qwen4 35B service completed all 24 checks sequentially. Total batch time was 54.976 seconds including registration checks and one model preload. The 24 timed request intervals summed to 37.872 seconds (0.910–4.760 each). The model received 19,325 input tokens including 1,892 cached, and generated 1,095 tokens. Separate reasoning counts were unavailable. Cost was $0. Each of five registrations across freeze, preflight, postflight, verification and grading reconstructed 48 scripted histories. Those 240 histories and 720 simulated replies are separate from the 24 measured requests. Offline development and subsequent replay add no live calls.

Run `python -m benchmarks.recheck_report` from this checkout for offline verification. It reconstructs the messages, confirms the scripted exchange hashes and the serialized live request digest, checks receipts and scoring, and compares the generated walkthrough byte for byte. The additional assignment, file and check evidence comes from an isolated replay. The original temporary workspaces were discarded. Use `python -m tests.recheck_browser` with Playwright installed and CHROMIUM set to the Chromium executable to test all screens.

This comparison rules out this extra review as a basis for automatic publication. It does not show whether a different prompt, stronger model or new allocation policy would be effective. The [first-use delivery test](../ordinary-return/results.md), resource allocation and broader benchmarks remain open.
