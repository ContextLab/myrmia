# Why the live radio check stopped on revision 28

**Failed on 17 December 2026.** The ordinary reader withheld the answer with diagnostic `insufficient`. The first writer and its correction each gave the right duration in numeric form. Both omitted the same necessary link, even though the relevant sentence was on the page. The fallback did not recover the evidence. No answer or citations were published. T5 stopped here.

The [contract](ordinary-radio-r28-contract.json) froze the literal answer “eleven minutes” and the three required sentences via the oracle digest. The [redacted result and audit](ordinary-radio-r28.json) have SHA-256 `2d337bd21f0a2a39922b5c512fdf04cb067d7a79bba38091b7b232a061f85017`. This supersedes the [offline status](README.md#radio-revision-28-offline-checks). It is one local correctness check.

## What the two writers saw

The question asks how long the original broadcast of the interval feature chosen for the premiere of the radio adaptation of *The Ash Orchard* ran. These are the three required links in the [public fixture](../../../benchmarks/hard_cases.py).

| Unit | Original evidence, paraphrased | Cited on both direct attempts |
| --- | --- | --- |
| 14 | *A Map of Ashes* was the only radio adaptation of *The Ash Orchard*. | Yes |
| 2 | The producer chose *The Borrowed Bell* for the interval of the radio premiere of *A Map of Ashes*. | **No** |
| 29 | The original broadcast of *The Borrowed Bell* ran for eleven minutes. | Yes |

Turns 26 and 28 received the same original bytes in order 14, 2, 16, 29, 19. The corrective instruction changed. Both returned one field equivalent to eleven minutes, spelled “11 minutes”. Each support vote was SUPPORTED with only 14 and 29. The controller found an unbound measurement twice. The votes failed to detect that the chosen feature had never been established in the cited evidence.

Fallback split the originals across three pages. Turns 30, 35 and 37 selected units (6, 7), (21, 22) and (26, 28). The first and third survived support and separate challenge scans across all 30 units. Turn 42 selected only the third premise. Its inference vote was SUPPORTED, but the measurement still failed to bind. The passing challenge check covers intermediate premises. No final answer reached field review.

## Was the spelling responsible?

After the run, I kept the two selected units and tested each other visible unit separately with the [measurement checker](../../../myrmia/measurements.py). This diagnostic did not modify any recorded proposal, rerun the model or award credit.

| Extra unit | 11 minutes | eleven minutes |
| --- | --- | --- |
| None | Missing title path | Missing title path |
| 2 | Bound via 14 → 2 → 29 | Bound via 14 → 2 → 29 |
| 16 | Unresolved scope | Unresolved scope |
| 19 | Unresolved scope | Unresolved scope |

Both spellings behave identically at this check. Binding alone cannot establish semantic support or guarantee publication. The frozen literal scorer would still reject a published “11 minutes” for claim and display. The actual run published nothing, so it failed claim, display, support and status.

## Verification and limits

All ten files, 5,448 bytes and four merge levels passed the delivery checks. The first 26 trace entries, including the probe, matched revision 27. After closing and reopening the reader, I reproduced authenticated replay and verified all 44 prompt digests. The Markdown download refused the unresolved answer before sending headers or bytes. The record includes six categorical judgments, selected handles and flags indicating whether the proposals matched the public answer or its numeric form. This report names the matching form. Full writer replies, prompt text, proofs and keys remain private. Repeating the authenticated audit requires the private local ledger.

Llama 3.2 3B used one local slot, four CPU threads, a 1,024-token window and 60% evidence space. The check used 44 of 64 calls and 164.665 of 600 seconds including in-run replay. It processed 15,692 input tokens and generated 659 tokens. It reserved 21,242 tokens in total, peaking at 915 on one call including margin. The aggregate RSS peak was 4,385,144,832 bytes over 628 samples. Private disk reached 5,304,320 bytes before export. External spend was zero.

Before inference, two attempts to load the pinned model in the same process as the manifest check crashed. Checking the manifest separately allowed the tokenizer control to finish. The script loaded the model for tokenization and supplied its own replies without running inference. The live worker ran in its own process.

In both the positive script and the live run the direct and corrective prompts used 394 and 411 input tokens respectively. Each had a **limit** of 170 output tokens. The script started with “11 minutes” citing 14 and 19, then supplied “eleven minutes” citing 14, 2 and 29. Its adverse control withheld the answer. This preflight tested prompt size and controller behavior. The live attempts both cited 14 and 29 and kept the same numeric spelling.

## Recommended correction

When a value is present but a relation is missing, ask a separate worker to identify the missing relation in the original passages. Require it to cite the connection and check that the relation actually holds for the requested subject and event. Keep the original selections, the proposed addition and the new judgment separately replayable. Never silently add a citation based on name overlap. Reject swapped subjects, remakes, negated selections, competing introductions and unsupported links. Test those cases alongside a valid multi-hop example in another domain before proposing another live check. Preserve the frozen scorer and report semantic equivalence separately.
