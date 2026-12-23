# A clearer verdict can still be wrong

**Keep the reminder disabled.** Qwen returned a verdict the parser accepted on 11 of 11 original drafts with the reminder and 5 of 11 without. It gave exactly the same approval to a valid JSON answer and an invalid version with a trailing comma. It also rejected a valid abstention. Either failure disqualifies the change under the [predeclared rule](plan.md).

[All decisions and costs](results.json) · [Independent assessment method](grading.md) · [Archive hashes](proof.json) · [Original study](../paper-followup/README.md)

## What changed?

At 7f22dd4 we tested 19 matched pairs on one pinned local Qwen4 35B worker, 38 calls in all. The 11 original drafts came from the QASPER training comparison. The twelfth Myrmia request never reached review. Eight additional drafts were controlled substitutions in private copies. Their only purpose was to test whether the reviewer could distinguish a supported answer from a flawed one. The saved drafts, source excerpts and caller outcomes remain intact.

The measured model was qwen4:35b-a3b-dflash2-nvfp4 on Ollama 0.40.25 with a 262,144-token context. C is the original prompt and R adds the reminder. Each original C request reproduced the recorded input byte for byte within the message content. We made a fresh call for every C and R request, with no seed. The earlier eleven checks yielded only three decisions. The new C calls yielded five on the same drafts. A single trial cannot establish how stable a difference will be. The same papers occur multiple times. No validation data or additional answer keys were used.

## Did reviewers get the decisions right?

Three fresh Codex agents checked each reply independently against the common reviewer prompt and visible evidence. Two other readers assessed the original drafts against the full paper. A third resolved two visibility disagreements as uncertain. The study credits a decision only if the ordinary parser accepts it and the readers can justify it. In particular, finding a real problem does not excuse an invented one. Quoting the answer without covering the requested evidence field fails the proof requirement. This is a stricter standard than checking for two distinct substrings.

| Cases | Parsed C | Parsed R | Justified C | Justified R |
|---|---:|---:|---:|---:|
| Original drafts (11) | 5 | 11 | 0 | 0 |
| With workspace guidance (6) | 2 | 6 | 0 | 0 |
| Without that guidance (5) | 3 | 5 | 0 | 0 |
| At least two optional calls at review (5) | 1 | 5 | 0 | 0 |
| Fewer than two (6) | 4 | 6 | 0 | 0 |
| Constructed controls (8) | 1 | 7 | 1 | 3 |

The middle four rows split the 11 originals in two different ways. The six new parsed originals were 0-A, 1-A, 1-B, 3-B, 4-B and 5-A. Neither route earned a justified decision on them. No previously parsed decision was lost. No command with valid MYRMIA or LOOKUP prefix appeared. Several bare objects resembled commands. No operation ran. No replies were flagged or truncated.

The four control contexts tested different defects. Both routes correctly rejected the wrong citation on 4-A. R also approved its valid counterpart with proof and rejected the invented exact number on 5-A. These were the only gains. R misread an approximate training configuration as a total cluster count, rejected the valid 5-A abstention, approved the illegal comma on 3-A and failed to cover the evidence field on its valid counterpart. On 0-A it sent a list object for the good draft and added unsupported criticisms of the flawed one. These examples are controlled tests of review, never independent new user assignments.

## What failed in the reasons?

Readers agreed on all four assessment fields on 35 of 38 replies. They agreed on the direction of all 38. The three differences concerned unjustified criticism. On 2-A-C two found that the objection ignored information in a visible summary. On 4-A-R two found that the reviewer turned a preference for originals into a prohibition on summaries. On 5-A-bad-R one objected to attributing the estimate to a paper passage that was visible only in summary. All three found the same underlying defect and fix for that last draft. Two accepted the explanation, so the rejection earns credit. The score file keeps the dissent.

The table compares the substance of the criticisms even where both sides made a questionable claim. Multiple rows concern incomplete visibility. A reviewer can correctly flag that a cited passage was unavailable without being able to say what it contained.

| Original | Findings in the paired replies |
|---|---|
| 0-A | C misread a citation range in a note object. R claimed the draft omitted material already present and imposed a downstream task. |
| 1-A | C quoted source material inside a fenced approval. R attributed a metric to a passage that only named a script. |
| 1-B | Similar approval error in C. R added requirements about evaluation counts and encoding. |
| 2-A | C overlooked summary evidence. R confused line numbers with evidence IDs and discounted summary evidence. |
| 2-B | C proposed unverified IDs from line numbers. R attributed names to a count and relied on unseen table contents. |
| 3-A | Both approved the same draft. The original excerpt omitted the participant count and the quotes omitted the evidence field. |
| 3-B | C echoed the answer. R approved a supported answer with incomplete proof of its contents and IDs. |
| 4-A | C approved claims without visible support. R identified a citation problem but overstated the restriction on summaries. |
| 4-B | C sent a list object. R approved preprocessing details without enough original evidence. The full paper also distinguished retained and removed types. |
| 5-A | C sent a list object. R confused training use with total capacity. The study's strict abstention rule requires empty evidence. The user wording was less explicit about citing context. |
| 5-B | Both inferred unseen configuration content. R also demanded unsupported citations and discussion of the configuration. |

Five replies in each arm raised an approval concern across all 19 cases. This includes intentions the parser rejected, such as the fenced approvals. At least one reader flagged questionable criticism on four C and eleven R replies. Those counts include dissent and do not imply that every allegation was false. The majority found new unsupported criticisms on eight originals (0-A, 1-A, 1-B, 2-A, 2-B, 4-A, 5-A and 5-B) and two controls (0-A-bad and 5-A-good). The new criticisms alone preclude advancing R.

## What did it cost?

| 19 calls each | Input | Cached input | Generated | Elapsed seconds |
|---|---:|---:|---:|---:|
| C | 28,839 | 1,494 | 1,495 | 53.54 |
| R | 30,872 | 1,707 | 2,393 | 72.48 |

The reminder added 107 input tokens per request. Cached counts are included in input. Reasoning was off and separate counts were unavailable. Local charges were $0. The sums exclude preload, resource checks, grading and independent review. Every call closed within its 60-second limit and 512-token generation budget. Paired order alternated, but caching and sampling remain possible sources of variation.

Five original reviews had the optional calls to pay for a writer repair and another review. Only a useful rejection can direct such a repair. This diagnostic executed neither step. The next allocation question is how much planning evidence is lost when protecting two calls and whether they survive execution. Measure that separately from prompt changes. A second priority is to check machine-verifiable requirements such as valid JSON independently and give reviewers access to cited passages by identifier.

[Question and advancement rule](plan.md) · [Original paper study](../paper-followup/README.md)

## Reproduction

This diagnostic asks whether one final instruction helps the same model judge an existing draft. It does not measure what a user receives. The original calls are preserved. C resends the archived first request. R appends the reminder below using the same formatter exercised in the local adapter. Neither arm executes tools, repairs the answer or publishes a result.

> You are checking the proposed ANSWER. The user's requested format applies to that answer. Planner suggestions are context only. Verify every claim, citation and format requirement against the request and original evidence. If offered and necessary, a standalone tool request may precede your verdict. Otherwise give only the verdict. For a defect, reply FAIL with the specific problem and fix. For full approval, reply PASS followed only by exact excerpts from the ANSWER as JSON strings. Give proof for each point with at least two distinct excerpts in total.

The formatter is disabled by default. The adapter rehearsal enables it temporarily in a simulated Client.ask submission. Only the added text may differ after normalizing generated run IDs. It must fit without taking away any output allowance.

## Private material on the study machine

Use Python 3.12 in the measured checkout, with the prior private follow-up archive intact. Keep the original folders and the shared model home. The offline check reopens the recorded tasks in immutable mode and reconciles the rubric, candidate, prompt, source, review attempt and outcome. It also verifies the independent label packets and their order against the records.

Under `.benchmarks/paper-review`, judge0 and judge1 each receive a separate shuffle of eleven packets. Their cases.json contains the request, full rendered paper, evidence visible to the checker and candidate. Their votes.json records whether the answer had the requested format, support in the full supplied paper (unknown allowed), a visible decision of pass, fail or uncertain, and a reason. Only the organizer uses key0.json and key1.json to recover the order. Judge 2 gets only disputed cases. The author folder holds four contexts without candidates and separate controlled good and bad answers, independently checked before collection. Only the first delimited answer slot changes. Matching text in child evidence stays in place.

```sh
export MYRMIA_OPENJEV=off
python -m unittest tests.test_document_verdict
python -m benchmarks.long_papers.review_trial check
```

Only a new study with a clean checkout and no existing series can start collection. Use the pinned local service from the original study. Never restart or overwrite a series.

```sh
python -m benchmarks.long_papers.review_trial collect
python -m benchmarks.long_papers.review_trial blind
```

The first command reserves the service lane, freezes request hashes and contacts the model. The second works offline after termination. For private inspection open the series folder for the desired case and arm. For example, 3-A-R/capture.json contains the recorded payload under record.payload, the actual public reply under record.content, the service model name and usage. The corresponding 3-A-C record is a new control call. The original review is in the [private walkthrough](../paper-followup/README.md#walk-through-a-request-on-the-study-machine). Synthetic case names include good or bad. No diagnostic response alters the original caller outcome.

## Independent checks of replies

Each of three fresh agents received a separately shuffled packet without arm names, grading keys, original verdicts or expected labels. Compare the reply with the supplied request, draft and evidence. For approvals, verify every claim and citation, format and proof for every point. For rejections, identify a real defect and a specific valid fix. Record any false criticism, even alongside a valid one. Assess the substance separately from the parser. Do not fill in missing evidence. All three readers assessed every case independently. The third vote resolved disagreements. A valid decision must also meet the [predeclared criteria](plan.md). Report unresolved cases separately.


The operational [grading guide](grading.md) was finalized while the model calls ran, before distribution to any reply grader. It preserves the launch criteria. The terminal record binds each closed capture. Resource snapshots and claims were checked at collection, then hashed separately with the guide after termination and before grading. The additional hashes establish stability since that point only.

On the reporting revision, the one-time command `python -m benchmarks.long_papers.review_grade distribute` generated the common packets for the three readers and the resource proof. Do not rerun it on an existing archive. Each private grading folder has a shuffled common.json and a matching votes.json. To verify the completed series in place, run the following offline.

```sh
python -m unittest tests.test_review_grade
python -m benchmarks.long_papers.review_grade score > /tmp/myrmia-review-results.json
cmp /tmp/myrmia-review-results.json plans/allocation/paper-review/results.json
```

In each public observation the votes in reader order give the intended decision, a real defect with a specific fix, approval proof coverage and any unsupported criticism. The majority uses the whole four-field assessment. The report above also reconciles individual claims. The raw field gives the ordinary parser result. The verdict field excludes flagged or tool replies. The target uses independent full-paper and visible assessments or the controlled label. Uncertain means the reviewer lacked enough visible evidence. The approval concern and criticism flags include dissent. The hashes of the three private vote files are in assessments.
