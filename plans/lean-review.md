# Review record for the Lean ledger addendum

[Lean addendum](lean-ledger.md) · [Evidence integration plan](evidence-integration.md) · [Earlier integration review](evidence-review.md)

Each reviewer was a fresh GPT-6.3 Astra agent without inherited conversation. Reviews were read-only. They covered the addendum and the same base design, identified by SHA-256 `6acb46747e3e63a9003117af9dcbd418be7990fb9857bba7983db76fdbec8072`. This record concerns the proposed design. Proof construction, kernel checking, backend feasibility and deployment require separate evidence.

## Round 1

Addendum SHA-256 `67aa90fc486cddcd06540d8f594b2ba803b2ea958458254a8c6fc8bc4cfa1d71`. Revisions required.

| Finding | Resolution |
|---|---|
| One route to a report can hide a missing page or a disconnected assertion. | Require the entire ordered input sequence, distinct consumed positions, terminal markers, paths into every published assertion and reconstruction of the rendering. |
| Blanket exclusion of retries or earlier generations can reject legitimate recovery. | Check eligibility at dispatch and acceptance, replay subsequent invalidations and retain each still-valid assignment exactly once. |
| Correct observed token IDs can be paired with incorrect source offsets. | Reconstruct the actual prompt under the pinned tokenizer, compare its role layout with the expected bindings and test wrong offsets into copied text. |
| Authentic individual rows can conceal missing invalidations or stale disk indexes. | Replay the full anchored journal, rebuild derived views and require complete range checks, bound checkpoints and a paging equivalence argument. |
| An outer digest failure can obscure missing inner checks. A weaker assurance mode might be substituted. | Test malformed histories sealed with valid test receipts as well as post-seal edits. Bind requested property, mode and version through publication. |

## Round 2

Addendum SHA-256 `8955a502ca74b9275155c1c44c1020c725d36ce101fb8275da1e22a265c8fd4a`. Revisions required.

| Finding | Resolution |
|---|---|
| A buggy extractor could lose a rival or change a verdict before sealing. | Require separate decoding of authenticated raw replies using reconstructed per-request dictionaries. Compare every record before filtering. Preserve the original receipts when testing altered projections. |
| A checker that stops safely on all large inputs might appear to meet memory goals. | Require successful large-case verification and restart within predeclared resource budgets. A near-end defect must fail for the right reason. Test resource exhaustion separately. |

## Round 3

Addendum SHA-256 `befa96d975e047fdec13e91ae054d142a0d839431c68102b7db92318f71524c2`. Revision required.

A genuine blocker could coexist with a free-form answer in a diagnostic. Restrict the theorem to a distinct checked output type with a fixed renderer, typed identifiers and evidence references. Reject extra prose, untrusted labels and answer-bearing attachments in the API, board and downloads. Leave interpretation of the evidence to the independent audit.

## Rounds 4 and 5

Both reviewers assessed addendum SHA-256 `894452e61580862faa4efc1a20f5f2d59cdb954dffcace6a5549e501fdba458d`. Round 4 was clean. The independent confirmation in round 5 found two issues.

| Finding | Resolution |
|---|---|
| All emitted assertions might pass while the writer omits an entire required goal or emits nothing. | Add a separate task-wide closure condition. Check the nonempty result, all mandatory output links, the overall review and quiescence. Reject empty and incomplete multi-part answers. |
| A real missing fact on a dismissed branch could justify a false abstention. | Require a current blocker on a mandatory goal after considering the remaining alternatives and invalidations. Reject a gap private to a dismissed branch. |

## Round 6

Addendum SHA-256 `af05e0a91937e6de04bfe44b6519996e1acdde9c37804cb2f0b259a12a48e0c3`. Revisions required.

| Finding | Resolution |
|---|---|
| The nonempty-answer gate applied only to the stronger closure property. | Put the nonempty, rooted payload check into delivery itself and reject an empty writer or formatting-only report in delivery-only tests. |
| A repack could leave a whole subtree outside the root while satisfying each local check. | Equate the actual leaf assignment IDs traced backward from the decision with the independent ownership set. Test an orphan branch even when the defective plan matches its own local receipts. |
| Synthetic fixtures plus prefill trials could miss a broken connection to the real reader. | Promote only combinations that pass a real anchored run from export through retrieval. Reject swapped or stale exports on publication and access. |

## Rounds 7 and 8

Both reviewers assessed addendum SHA-256 `057826d293d0538b1249665dcf6e8c5aa42ca2878d9c85063bb70980fce8fcc8`. Round 7 was clean. Round 8 caught a conflict with the reader's requirement that a completed answer have no unresolved obligations.

The revised plan commits a checked diagnostic to its own record while the task remains unresolved and the answer pointer stays unset. The end-to-end test now distinguishes the two transitions, tests restart and invalidation and checks that answer routes remain blocked.

## Rounds 9 and 10

Two fresh independent reviewers returned **clean at plan level** on the same unchanged addendum SHA-256 `cda3a7c9661f5758ebefa588022448a6ceba97c503427283fdb421038ed38e60`. No open design findings remained. The reviewed scope includes the proposed theorems, trust boundaries and promotion gates. Neither review establishes feasibility or proves the theorems.
