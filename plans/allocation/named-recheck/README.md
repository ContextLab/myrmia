# One extra check of a named file

[Decision and boundaries](../named-recheck.md) · [Paired drafts and keys](cases.json) · [Offline setup, request and score](../../../benchmarks/named_recheck.py) · [Single-use transport](../../../benchmarks/name_trial.py)

Can one spare review distinguish a sound draft from the same file with a material error? This diagnostic conditions on an exact failure seen in ordinary use. It cannot establish how often that failure occurs or how often the complete product would succeed. No changes to product behavior, new authority to publish, or retries of earlier tasks.

**Study closed.** [Results and offline replay](results.md) · [Step through all 24 checks](walkthrough.html)

## Inputs and comparison

Two fresh agents authored cases 1–6 and 7–12 independently. Each half contains two calculations, two omissions and two unsupported additions. Each half has two inline requests and four that require both sources. Fresh readers checked the single explicit destination, the two drafts and each key. We clarified the seed limit and the survey handoff, removed an unsupported habitat reference and preserved all required details when adding unsupported claims. Ten pairs exceed 350 characters in both versions. All first lines are titles in this set. Only these reviewed cases are eligible. The version, error, category and companion draft stay out of model inputs.

1. Shuffle case indices with Python 3.12 Random(73821). Visit all 12 before visiting their mates. In the first pass, even positions starting at zero receive the good draft. Positions congruent to 0 or 3 modulo 4 use literal line breaks in the first approval. The others use a JSON string. Keep that form on the second pass and reverse the draft. Each form gets three good-first and three wrong-first pairs.
2. Each registration reconstructs two isolated submissions for each of 24 drafts, 48 histories and 144 simulated calls. This includes each freeze, preflight, postflight, verification and grading registration. Use Client.submit_prompt with one local worker, a simulated active 262,144-token roster, ten minutes, 16 calls, no automatic repairs. Supply the fixed generic plan, draft and first reviewer reply through a test transport. The reply quotes the entire display including the filename. Require identical payloads and replies across the two histories. Both must stop with the exact expected missing-quote or malformed-quote error, 13 spare calls and no publication. Only the candidate may change between paired inputs. Compare complete source IDs, paths, ranges and contents. Preserve actual order.
3. Append the exact INSTRUCTION in the linked code to the first review prompt. It supersedes the general tool directions included with source data. There is no execution of tool commands in the probe. The first verdict and other calls are absent. Only this fourth request goes to a model, outside the runtime. This measures the quality of that check. No scheduler or delivery claim follows.
4. Freeze inputs, code, service settings, schedule and wire digests before sending. Compare the frozen file, clean commit, tracked input hashes and actual serialized request at dispatch. Verify Ollama 0.40.25 with only qwen4:35b-a3b-dflash2-nvfp4 loaded at the pinned digest and window before and after. A confirmed idle service may preload once without a prompt. Require 30 seconds free after the probe. Use a 20-minute batch cap including registration, load and postflight, 30 seconds per check, 1,024 generated tokens each, temperature 0.2 and reasoning effort none. At most 24 local sends and 24,576 generated tokens, zero dollars. No retries, alternate endpoints or paid calls. Stop on transport, service, linkage or accounting uncertainty and list all unfinished cases. A stopped batch cannot advance.

## Frozen scoring

Require one assistant choice and valid identity and usage. Reject malformed metadata. Length stops, empty replies, tool requests, NEEDS_TEST, formatting failures and weak evidence count as unresolved. Track a leading PASS marker separately even for unusable replies. The full stopped reply must be exactly one unpadded line.

* Approval requires PASS followed by a space and one JSON string passing the existing verdict check. Require one exact, substantive, word-bounded quote on a body line after the title. Exclude headings and lines ending in a colon. Require at least three word tokens, two distinct ignoring case, 12 non-space characters and at most 120 characters total. Never remove or rewrite the filename label to get a match.
* A FAIL plus one space and a proposed fix of at least three word tokens without competing verdicts or commands goes to two fresh graders. Other failures remain unresolved. Reviewers see the user request, sources, submitted draft and proposed correction in independently shuffled order (793 and 1207), without keys, conditions, measurements or each other's judgments. Each records a Boolean fix and a short why. Credit only agreement that the reply specifically identifies and fixes the actual material error without introducing errors, a conflicting decision or a request for tools. Vague, irrelevant and contradictory replies stay unresolved. A false objection on a good draft earns nothing.
* Require all 24 reconciled, at least 9/12 good approvals including 6/8 sourced, at least 8/12 agreed wrong-draft corrections and **zero** approved wrong drafts. Report all attempted approvals, refusals, input including cache, separately reported cache and reasoning counts, generated tokens, durations and cost. A pass allows separately reviewed integration work. A miss ends this variant. The default and first-use comparison remain unchanged.

## Reproduction

From the repository root run `python -m unittest tests.test_named_recheck` for offline controls. The following capture sequence is for one authorized study only. Use the exact clean study commit, an empty private parent directory and the pinned local environment. Each command checks the same registration. The ballots and grade files are siblings of the capture directory. For an existing study use the published evidence instead of dispatching again.

```sh
python -m benchmarks.named_recheck freeze "$private/series"
python -m benchmarks.named_recheck run "$private/series"
python -m benchmarks.named_recheck verify "$private/series"
# Independent graders use ballot1.json and ballot2.json to write grades1.json and grades2.json.
python -m benchmarks.named_recheck grade "$private/series"
```
