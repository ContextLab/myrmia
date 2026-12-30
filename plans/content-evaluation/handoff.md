# What if the writer receives every located finding?

The [replay](findings.md) showed that some original words disappeared before writing. Keep the earlier reading fixed. Test whether a writer does better when it receives every located phrase, and whether the reader’s interpretation helps. Reuse all 12 development requests from [reading in pairs](revision-results.md). This isolates one writing decision. It cannot establish performance on a new task, on a larger collection, or for Myrmia as a whole.

## Compare four views

The writer sees the ordinary assignment, including the directions actually recovered from any oversized prompt. It receives no previous answer or grade.

| View | What changes |
|---|---|
| D | Repeat the earlier ordinary writer prompt exactly. This measures repeat variability alongside the original answer O. |
| I | Include every located phrase and surrounding original text, with all alternative locations. |
| N | Add the earlier reader's explicitly fallible interpretations to I. Exclude unlocated remarks. |
| X | Use the space for remarks to show more original text around the same matches, as close as possible to N's token count without exceeding it. |

[Build the views](handoff.py) from the actual ordinary calls before the first answer attempt. Use every located observation, including those marked related. Expand by equal byte distances on either side, cutting only at valid character boundaries. Merge within one occurrence only. Try radii from 0 through 2,816 in steps of 16. Require all matches and notes to fit without expansion. Take the largest radius fitting I and N together. For X, minimize the nonnegative token difference from N over equal or larger radii, preferring the larger radius on ties. All four use the ordinary writer's framing and final reminder. [Offline tests](test_handoff.py) use no model.

All 12 requests fit. X uses 0 to 72 fewer tokens than N except for H2 and H3. For those two it cannot expand beyond I within the grid, leaving gaps of 404 and 470 tokens. Six of 32 earlier cases could not fit all their code findings and notes at zero radius. They were a separate feasibility check. They show why this experiment cannot be the whole solution.

## Keep the run independent

Freeze inputs and checks before generation. Use the same local Qwen model and provider settings as the previous study, with no thinking, tools or truncation. The window is 4,096 tokens with 256 for framing and 1,024 reserved for generation. Start at 512 and use ordinary identical-prompt retries on length when they fit. Rotate D I N X over papers, books, code and conversation in each of the three rounds. Rotate left by the zero-based family position plus zero-based round. Wait for all 48 writer turns and their retries to close before looking at any output. Incomplete answers count as failures. A transport or integrity error invalidates the run. Check the model and every actual exchange, then replay offline.

Compare to O and both prior whole-input calls W and W2. Two independent reviewers per request see the complete inputs and reference plus all distinct anonymous replies in independently randomized order. Grade complete, presentation issue only, or failed. Missing answers fail. Lock before separate reviewers trace any gain or loss to the originals and the notes. An ungradable task blocks advancement.

Count both complete and substantively correct answers, requiring two positive votes. Report both actual results and results excluding any path with an attempt requesting more than 1,024 tokens through that endpoint. Include the reused pre-answer reading calls for the new writers. Preserve earlier grades separately. Record paired wins and losses.

## Decide before seeing results

To advance, I or X must beat both short controls O and D on substance. N must also beat I and X. Protect each complete and substantive success of those controls and W and W2, including a single positive vote from current or earlier locked grades. Require two fresh positive votes or an identical eligible nonempty answer. Identical disputed replies never raise the totals.

Require the same non-paper gain in both tables. Both reviewers must accept the candidate and reject each required short comparator on substance. No missing comparator or earlier positive vote can establish this gain. For I or X require a correction using words whose information was absent from the ordinary writer prompt. For N require a supported statement in a note that was absent even in paraphrase from the other prompts and that corrects an answer missed by O, D, I and X. This is a check for a plausible explanation, not a causal estimate. A gain would still need new end-to-end testing.
