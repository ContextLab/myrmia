# Why the small-model paper comparison is still blocked

**No papers scored.** After the [two transport probes](paper-transport-results.md), we exercised both callers using scripted model replies. The [access control](scripted-access.md) exposed a generation limit that depends on a few spaces, a difference in what the prompts say the model can do and a lost correction. These are development tests. The responses, templates and token counts are simulated. No model answered the field-log question in this test.

## What fits after a full page read?

Both callers started with the same Bay log question and 593-byte sample. The original direct instructions, like Myrmia’s planner instructions, omit the syntax for literal search and outline. The Myrmia writer received the longer instructions and 618 bytes of log text. The additional 25 bytes contain no evidence about the Bay count. We also gave the direct caller the writer’s generic help with its original 593-byte sample. The script used a listing, an invalid offset, a full page from offset zero, a search for the correction, then an overlapping read at offset one.

| Proposed output allowance immediately after the full page | Compact JSON | Original JSON spacing |
| --- | ---: | ---: |
| Client writer | 218 · stopped | 215 · stopped |
| Direct with short help | 891 | 884 |
| Direct with full help | 513 | 510 · stopped |

The unedited scripted read in the original spacing is `MYRMIA {"read": 0, "offset": 0}`. Removing three spaces changed the full-help direct decision at the 512-token minimum. Older retained exchanges add other differences. Both Direct variants used the current Client’s 63-byte wrapper around each tool result. The archived direct script returned the plain JSON. Never count this as a model quality difference. In each Client control four simulated generations preceded the stop. The Client made two more proposals after the guard refused the fifth. Both were refused before dispatch. Seven logged intentions do not mean seven generations.

## What remained in view?

On separate observation copies without the guard, the scripted workspaces returned identical pages and errors for the five operations. Every immediate result was visible on the next send. The literal July 19 correction disappeared from the final writer input for both Myrmia and full-help Direct after the overlapping read. Short-help Direct retained it. The Client observation ended in a verification error over required source ranges. An answer supplied by the simulator earns no delivery credit. The notes held the same logical content with different metadata overhead. We compared bare JSON, malformed commands, spacing, clarification versus mixed operations, repeated commands, unknown operations and outline ranges separately.

In the separate mixed question and read test, the unguarded Client accepted the scripted answer and approval after reading only bytes [0, 1024). None of its four sends contained the original correction line. The proposed continuation had just 205 tokens. This demonstrates why an accepted answer alone cannot qualify access. The offline simulator replaced the transport lease and model metadata response as well as chat dispatch. It cannot establish real routing or lease behavior.

The first offline diagnostic stored mutable references in the duplicate guard snapshots for Client sends 2–4. The independent dispatch copies remained valid. We retained that diagnostic and reran separate scripted copies with immediate snapshots and per-call comparison. The [observations](scripted-access-results.json) use the corrected copies. The note lengths include event metadata and can vary. Message bytes include all repeats and exclude chat framing. The simulated token counts are useful only for exercising the guard.

**Decision.** Keep the pilot blocked. Reserve a feasible common output allowance before packing history. Compare the current page and the ability to reopen earlier evidence. Require both scripted and real access checks, including delayed dispatch and recovery, before any new paper trial. These tests compare tools, not unassisted retrieval. They leave the original twelve-paper manifest and all validation questions untouched.
