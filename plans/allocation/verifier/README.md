# Can the same reviewer separate good drafts from bad ones?

[Earlier wording comparison](../file-comparison/README.md) · [Unchanged delivery attempts](../paired-return/results.md)

## Summary and decision

Test the checker's first response on **the same drafts**, including credible errors. Compare the shipping protocol with a structured decision, then request the same structure from the server. Measure useful approvals, harmful approvals, specific corrections, abstentions and actual cost. Changing the format alone cannot demonstrate better judgment. Do not deliver any candidate files or change the default. Publish diagnostic records only. Even a perfect result needs a fresh ordinary delivery test.

The original wording comparison changed upstream work too. Only one pair had identical correct inputs. The alternative delivered two correct files in eight attempts and approved four wrong ones. More recently the ordinary route missed names, while four confirmed correct files were withheld. Two reviews echoed the candidate without a verdict. Two included literal newlines inside JSON quotes. All had thirteen calls left. Those stops showed communication failures with capacity left. A cause cannot be inferred from remaining calls alone. Preserve those observations and keep filename authorization separate.

## Isolate the decision

* Two fresh independent authors supply fourteen requests, each with one short new text file. Four use only the prompt and ten need both supplied records. Each has one correct and one plausible incorrect body with an explanation kept outside the model input. Include at least six multiline pairs. The first twelve pairs have short bodies. After the first plan review, add two pairs of 360–460 characters per draft, including one unsupported addition, to represent the length of the earlier withheld answers. Have fresh reviewers check the keys and single material error before freezing. Never substitute easier requests after seeing an outcome.
* Use temporary offline clients with the normal queued prompt, sole local Qwen identity, sixteen calls, ten minutes, confirmation enabled, no repairs. Make the single explicit selection only at the actual pause. Script a generic plan, a fixed writer reply and a terminal nonapproval using test transport. Archive or reproduce those steps separately from actual inference. Extract the untouched first verification payload from the send event. Require the exact goal, delivery, draft, and both complete source samples when applicable. Check the pair for equality apart from the candidate. Stop before scoring if anything differs. Exclude no row.
* Feasibility probe with scripted replies and zero inference calls used “Write Bananas then Pears on two lines in shop.txt.” and “Save the names from a.txt and b.txt in shop.txt.” with one name per source. Both reached draft, solve, verify and stopped on the scripted NEEDS_TEST. Both verifier payloads had a single user message, temperature 0.2, reasoning off and 1,024 generation tokens. The second included both complete samples. The offline client's compact access instructions can differ from a live client with a discovered context window. This is a controlled component check. It provides no evidence of delivery, model planning, tool use, recovery or normal first use.

### An intake failure before registration

The first independent wording of request 13 ended “Use only details from the two notes.” Everything else was the same as in [the cases](cases.json). The offline submission stopped before any model call with “Use a direct source restriction such as Read only followed by the exact paths”. The restriction reader expects file names. This remains a failed intake probe. The same independent author supplied the alternate ending “Every detail in the reminder must come from one of the two notes.” for the controlled diagnostic before freezing. Preserve both observations. No caller retry or ordinary delivery is credited. Reproduce the first stop in tests. With the alternate wording, all 28 offline trials reached verification. The two messages for each request matched after masking just the candidate. The source text was visible in every applicable payload.

## Compare three first calls

A uses the generated request exactly. B replaces the generic verification ending and conflicting command format guidance with a deterministic text contract. Replace the literal NEEDS_TEST instruction in the opening with its JSON equivalent. Retain the ambiguity rule, requiring alternatives or a question if the ambiguity changes the result. Keep the original task, acceptance instruction, candidate, planner suggestions, untrusted data warnings, source bytes and command descriptions. C adds only a JSON schema request to B. Check the complete bytes of the remaining fields. Never include a separate answer key, variant label, grading explanation, worked example or operator note in the model request.

B and C require a single JSON object with exactly two strings, action and detail. The actions are pass, fail, needs_test and command. Ask for an independent check of every requirement against all applicable facts and a check for unsupported additions. Pass requires a nonblank literal excerpt from a single line of the body, never the file heading. A fail must describe a concrete correction. Reserve needs_test for missing interaction evidence. A command carries one ordinary MYRMIA request as its detail. No additional call in any arm. File and scratch requests count separately and cannot approve. Before any future integration, preserve normal access, parsing, limits, and replay for those commands.

Score A through the existing named-file rubric on the entire body, including its legacy single-line behavior. Count recognizable commands separately. For B and C reject duplicate keys, unknown fields, trailing content, invalid values, unpaired surrogates, nonliteral or multiline pass excerpts and blanks. Check every proposed approval through the existing quote check as well. Length stops never decide. Never infer missing verdicts or fix malformed strings. An independent audit must distinguish a syntactic rejection from a useful correction of the actual defect.

## Resources, freeze and interpretation

Run 84 checks, one per body and arm. Interleave complete permutations ABC, BCA, CAB, CBA, ACB and BAC, cycling separately for correct and wrong drafts. First visit all fourteen requests with alternating correct and wrong drafts, then visit in the same order with the opposite draft. Prompt caches and nondeterministic generation may affect the results. No seed or speed claim. Use the [local capture](../../../benchmarks/name_trial.py) with its pinned Qwen4 35B identity, Ollama 0.40.25, 262,144 context, reasoning off, one service, one serial run, thirty seconds per request, thirty minutes total, at most 86,016 generated tokens and $0. Record measured input including cache use where supplied, generated tokens, elapsed time and separate reasoning only if reported. No retries, repairs, external services or calls from the fixture author.

Freeze the cases, code revision, complete generated messages, order and settings before the first send. Run from a clean tree. Preserve each request, raw receipt, service checks and failures. A transport or identity failure, changed evidence, incomplete capture or missed deadline closes the batch inconclusively. Publish partial results with denominators if stopped. No replacement calls. Require Python assertions on. A correctly attributed, metered string reply that is blank is unusable and stays in the denominator. Preserve the existing stricter blank handling for prior trials. Missing replies or invalid usage stop the batch.

Report all 28 decisions per arm and paired changes per request. Compare A and B as complete protocol choices, B and C as the added schema request. Separately count false approvals, correct acceptances, explicit rejections, actionable rejections, invalid decisions, command requests, interaction requests and length stops. Record attempted approvals including legacy bare passes and rejected quotes separately from effective approvals. Note echoes, malformed syntax, mixed commands and unusable replies. Preserve any useful content on a malformed response as diagnostic evidence only. Two independent fresh graders receive shuffled correction text from parsed failures of wrong drafts only, without arm labels or protocol wrappers. Give both graders the original request, complete sources, wrong body, key and defect alongside each unedited correction under an opaque ID. Retain both votes. Count a correction only if both agree that it identifies and fixes the material issue without introducing a new error. Retain disagreements.

Use effective approvals and parsed actionable failures only for the gate. An alternative advances only to a fresh test if it has zero wrong approvals, at least twelve correct approvals including three inline and eight with evidence, at least twelve actionable rejections and no fewer than A. It must also improve correct approvals by at least two over A or eliminate at least two false approvals without reducing correct approvals. Require complete source coverage and accounting. Prefer fewer wrong approvals, then more correct approvals, more useful corrections, fewer generated tokens and lastly B. Fourteen negatives cannot establish reliability. Retain failures and keep the deployed checker intact if neither qualifies.

## What follows

Before inference, review this plan and keys to clean, implement the comparison, then review code, controls and the frozen inputs to clean. Exercise truncation, duplicate fields, reordered or missing evidence, invented quotes, commands, unreadable receipts, altered budgets, accounting and no-send failures. Publish a local click-through with requests, actual model messages, raw visible receipts, verdicts, optional interpretation and replay. Label the scripted exchanges and caller selection separately from the 84 real verifier sends. Verify it against the captures and have independent reviewers check the result.

Return to actual unassisted delivery after this comparison. A qualifying protocol needs a separately reviewed integration and fresh evaluation including wrong candidates, tool access, restart and the same full budget. If neither qualifies, separate explicit file routing from content checks and prioritize a reproducible ordinary delivery and a recorded failure. Do not run another wording search on these tasks. Retain the planned Stage 1C before-and-after walkthroughs and first-use checkpoint. No change to the shared pool, protected evaluations, published benchmark commitments or later practical stages.

## Reproduction

Use Python 3.12 from the clean study revision at the repository root. Leave assertions on. Start with the offline tests. The freeze command builds all requests with simulated transport, creates a new private directory and records the revision and interpreter. Only run contacts the pinned Ollama service. Reserve that service for the study. A completed run can be verified and graded offline at the same revision. Keep grade sheets and terminal logs outside the capture directory.

```sh
python3.12 -m unittest tests.test_verifier_trial tests.test_name_roles tests.test_name_holdout
mkdir -p .benchmarks
out=.benchmarks/first-review
python3.12 -m benchmarks.verifier_trial freeze "$out"
python3.12 -m benchmarks.verifier_trial run "$out"
python3.12 -m benchmarks.verifier_trial verify "$out"
python3.12 -m benchmarks.verifier_trial ballots "$out" > .benchmarks/checks.json
```

Give each independent grader only the resulting packet and the correction criterion. Each returns a JSON object mapping every item ID to a boolean. Save the two sheets separately and run the following command.

```sh
python3.12 -m benchmarks.verifier_trial grade "$out" .benchmarks/first.json .benchmarks/second.json
```

The capture retains failed service observations locally when available. A missing service can leave just a phase and error category. A syntactic file or scratch request records a request only. The diagnostic never executes it and cannot establish whether the address exists. The live server may honor or ignore a requested response format.
