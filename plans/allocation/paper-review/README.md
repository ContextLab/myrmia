# First replies from document reviewers

[Question and advancement rule](plan.md) · [Original paper study](../paper-followup/README.md)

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

Each of two fresh agents gets a separately shuffled packet without arm names, grading keys, original verdicts or expected labels. Compare the reply with the supplied request, draft and evidence. For approvals, verify every claim and citation, format and proof for every point. For rejections, identify a real defect and a specific valid fix. Record any false criticism, even alongside a valid one. Assess the substance separately from the parser. Do not fill in missing evidence. Use an independent third vote for disagreements. A valid decision must also meet the [predeclared criteria](plan.md). Report unresolved cases separately.
