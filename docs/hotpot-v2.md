# Evaluating the evidence reader

The comparison asks whether the evidence reader improves both the answer and its supporting citations. It separately measures what changed when we removed the example answer from the older prompt. A blinded review asks a different question. Could a reader establish the answer from the specific text cited?

## One development check

We ran the four controls on the first question in the earlier 16-question pilot. Only the full-context control gave the exact answer, Ten Walls, and both supporting sentences. The other three answers were incorrect. This question is excluded from the evaluation.

| Control | Calls including probe | Prompt tokens | Generated tokens | Seconds | Joint F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original reader | 22 | 7,909 | 550 | 77.633 | 0 |
| Reader without example | 22 | 7,843 | 681 | 86.548 | 0 |
| Prefix | 2 | 868 | 8 | 10.267 | 0 |
| Full | 2 | 2,343 | 10 | 23.055 | 1 |

The four controls used 48 local calls in 197.503 seconds, including four generation probes. All had usage receipts. The largest single-process peak resident size was 5,142,560,768 bytes. This check establishes that the controls run on the instrumented backend. It cannot measure the evidence reader's effect.

## Seven-arm development result

A subsequent run on this same excluded question used one local Llama 3.2 3B slot and four CPU threads. We recorded 148 calls and 568.51 seconds with no missing usage receipts. Each control was rerun in the same study. Scoring assigns zero to an unresolved result.

| Arm | Calls | Prompt tokens | Generated tokens | Seconds | Result | Joint F1 |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| Original reader | 22 | 7,920 | 557 | 86.851 | Andrius Mazulis | 0 |
| Reader without example | 22 | 7,888 | 732 | 88.788 | Tomas Berzina | 0 |
| Prefix | 2 | 868 | 8 | 11.201 | C0 | 0 |
| Full | 2 | 2,343 | 10 | 25.401 | Ten Walls | 1 |
| Evidence | 33 | 12,753 | 228 | 113.926 | Unresolved | 0 |
| Without retrieval | 34 | 13,193 | 225 | 126.362 | Ten Walls | 0.5 |
| Without challenge | 33 | 12,753 | 228 | 115.983 | Unresolved | 0 |

The evidence reader's preliminary answer contained the right name. It withheld publication when the model marked three pairs of passages as conflicts. The pairs concerned distinct subjects or properties. This led to a follow-up build that checks the scope of each possible disagreement against the originals. The comparison above is one development observation and remains separate from the fresh panel.

## Recheck after reviewing conflict scope

We repeated all seven arms on the same excluded development question. This
build separated statements about different subjects or properties. It used
168 calls in 825.091 seconds. All calls had usage receipts.

| Arm | Calls | Prompt tokens | Generated tokens | Seconds | Result | Joint F1 |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| Original reader | 22 | 7,920 | 557 | 95.942 | Andrius Mazulis | 0 |
| Reader without example | 22 | 7,888 | 732 | 186.409 | Tomas Berzina | 0 |
| Prefix | 2 | 868 | 8 | 11.643 | C0 | 0 |
| Full | 2 | 2,343 | 10 | 25.000 | Ten Walls | 1 |
| Evidence | 47 | 20,724 | 269 | 187.034 | Ten Walls | 0.5714 |
| Without retrieval | 34 | 13,193 | 225 | 184.409 | Ten Walls | 0.5 |
| Without challenge | 39 | 15,362 | 253 | 134.654 | Ten Walls | 0.5714 |

The evidence reader returned the exact answer. Its supporting-fact F1 was
0.5714. The full-context control used fewer calls and recovered both gold
facts exactly. We used this question for development, so it cannot establish
how often either outcome occurs on new questions.

## CPU settings for the three studies

Run `export MYRMIA_CPU_THREADS=4` in the study shell before preparation. The default is eight threads. Run Museum, HotpotQA and Oz serially. Each single-slot study records the effective setting in its manifest and starts its worker with that setting. Keep the same value for preparation, checks, inference and scoring. A changed setting stops the operation. Scoring reconstructs the expected backend identifier from the frozen thread count, model, library hashes, context, slot count, epoch and template for each receipt. The early one-question controls predate thread binding and retain their original snapshot.

## Museum shipment

The frozen fixture has 15 operative bindings. Concatenating the distinct route labels in order took 1,104 tokens under the pinned tokenizer, exceeding the 1,024-token window. The oracle parses the serialized documents independently. It changes each operative mapping in turn, checks that the destination changes and verifies that both negative cases admit two incompatible destinations.

~~~sh
# Run freeze only when reproducing the original fixture in a fresh checkout.
python -m benchmarks.museum_chain freeze
# Pick an unused study directory and keep it for all four commands.
study=.benchmarks/museum/reproduction
python -m benchmarks.museum_chain prepare --folder "$study"
python -m benchmarks.museum_chain check --folder "$study"
python -m benchmarks.museum_chain run --folder "$study"
python -m benchmarks.museum_chain score --folder "$study"
~~~

If `.benchmarks/museum/frozen.json` already exists, start with `prepare`. It checks the original digest and captures a second snapshot with the code, runtime and call budget. Each case allows one dispatch and up to 400 calls. Use `score` to replay the recorded run without inference. For a single case, append `base`, `flip`, `absent` or `opposed` to `run` or `score`. Keep failures alongside successes.

The controller retrieves competing records and shows the full original keys and short prefixes. Starting with protocol 3, the handoff uses local labels for the two previous outputs. The signed request retains their original turn IDs in order. The scorer checks a sealed measurement against the complete turn stream, even on a paused run.

The fourth build introduced local key names, such as red and blue. The controller assigns them using a deterministic ordering of the distinct input keys, independent of their outputs. Matching a name in the prompt is enough to choose a line. The model chooses, verifies the selected original and confirms the letter in a separate call. A selection must match the complete input key. The model can decline a handoff.

Protocol 4 on the fifth build adds a check for the terminal writer. It receives the last verified letter, the preliminary tree result, both originals and a grammar allowing both destinations and UNKNOWN. The choices are sorted without reference to the verified destination. A wrong choice blocks publication before review. UNKNOWN leaves the answer unresolved. Both the ledger and scorer require the exact original spelling. This measures extraction from a selected record. The controller helps with exact key comparisons and the model does not have to memorize the sequence or generate arbitrary place names.

The controller resolves that letter to the next key. This measures assisted traversal of explicit mappings. The audit checks every choice, the ordered citations, the consumed inputs and the final decision. Missing and conflicting links require the entire grounded prefix. The missing case also needs a complete fallback scan. In the conflict case the diagnostic must cite both originals. The audit removes a middle step and changes both a choice and an intermediate result in separate replay tests.

## Freeze a study

Use the full distractor validation JSONL from the [benchmark instructions](benchmark.md) and the archived pilot bundle. The archive contains the original source, predictions, timing logs, SQLite backups and both sets of scores, including the whitespace failures. The harness verifies the dataset, archived source hashes, local Llama 3.2 3B weights and pinned macOS native libraries. Preparation stays offline. Use a fresh folder for each study.

~~~sh
python -m benchmarks.hotpot_v2 prepare .benchmarks/hotpot.jsonl .benchmarks/v2-preview
python -m benchmarks.hotpot_v2 check .benchmarks/v2-preview
~~~

The preview fixes an exploratory panel of 128 questions and 640 scheduled arms. It cannot launch. We exclude the first 1,040 IDs in the original hash order, covering earlier experiments and the pilot. We also exclude the inspected question with a gold sentence index of 902 in a five-sentence article. Supply any further inspected IDs with `--exclude path`, one ID per line. Eligible IDs are sorted by SHA-256 of `myrmia-v2/` plus the ID. The first 64 IDs under the separate `myrmia-blind-v2/1024/` hash within this panel receive independent review. No length or annotation filters apply. We lack a powered sample-size calculation from comparable paired runs, so the estimates remain exploratory.

The historical rates project about 33 hours if the evidence arm uses all 128 provisional calls at the earlier reader's average per-call rate. This is a planning scenario. Run the seven-arm development profile before freezing the actual panel. The default profile uses the first pilot question. Increase `--count` up to 16 to sample more pilot cases. The two development variants restrict the evidence reader to initial selections or suppress its challenge pass. They write private diagnostic records and cannot publish an unchecked result through the Reader.

~~~sh
python -m benchmarks.hotpot_v2 prepare .benchmarks/hotpot.jsonl .benchmarks/v2-dev --kind development --count 1
python -m benchmarks.hotpot_v2 run .benchmarks/v2-dev
python -m benchmarks.hotpot_v2 score .benchmarks/v2-dev
python -m benchmarks.hotpot_v2 prepare .benchmarks/hotpot.jsonl .benchmarks/v2-panel --profile .benchmarks/v2-dev
~~~

The final command replays the development receipts and requires a successful preflight for each arm. It prints a new estimate from mean development seconds per arm, including failures. The common reader cap is 125% of the largest observed development call count, rounded up to 16, with a floor of 64. This cap includes generation probes. All generation uses one local CPU slot, greedy decoding and fresh KV state. External API charges are zero. Electricity, machine occupancy and reviewer time have a cost. Timings depend on other processes. A one-question profile gives a particularly uncertain forecast.

The development and panel snapshots must match. To continue on that build after checkout updates, run preparation from `.benchmarks/v2-dev/source`, using absolute paths for the dataset, profile and output. The manifest freezes the build and the complete order before dispatch. Five cyclic rotations and their reversals follow a seeded shuffle. Each arm occupies each position either 25 or 26 times in 128 questions. All arms receive identical labeled originals except the prefix, which gets as many leading whole lines as fit. The two legacy arms use the earlier complete tree, instructions and directions. The matched arm removes just the Paris example. The evidence arm requests the same short answer through its structured contract. It constructs citations from checked spans. The prefix and readers use 1,024 tokens per slot. Full uses 8,192. A nonfitting full request remains a failure.

## Run and reproduce

Start the large study separately, after reviewing its time and call estimate.

~~~sh
python -m benchmarks.hotpot_v2 run .benchmarks/v2-panel
python -m benchmarks.hotpot_v2 score .benchmarks/v2-panel
~~~

Use the same run command after interruption. Before dispatch, the controller signs a reservation with the start time, budget and run ID and records it in SQLite. It stores an independent signed copy of the complete result before committing the prediction. Keep the private receipt directory intact. Checks rely on the trusted local controller and cannot protect against an attacker who can replace its secrets or roll back all copies together. It binds the budget, request or reading ID, source snapshot and authorization. Committed responses survive a crash before JSONL export. An uncertain direct dispatch counts as failed with unknown usage. A stopped hierarchical run retains its own ledger and cannot restart under another model epoch. No selective retries or replacements occur. The scorer requires every scheduled record, replays receipts offline and stores one score per pair. Avoid sharing controller keys or the blind key.

Each study retains `manifest.json`, `inputs.json`, a scoring-only `sidecar.json`, `source/`, `trial.db`, per-reading databases under `state/` and control keys under `keys/`. Keep the entire private directory for offline replay. The per-question export is `items.json`. Its run IDs locate raw prompts, outputs, token lists and receipts in the databases. Inspect `scores.json` for all six metrics, status counts, recall, scratchpad use, known usage, unknown charges, time, peak memory and paired contrasts. Summary memory is the maximum individual process high-water mark across controller and exited workers, without summing or double-counting shared memory. The controller seals elapsed time, process peak memory and the recovery flag when it commits an arm. Replay checks the seal. Time on a recovered arm can include downtime. Its peak covers the recovery process and can miss the peak of the interrupted process. The measurements rely on the host clock and operating system. A malformed reply with a valid inference receipt counts toward usage. The scorer independently checks the rejection and assigns zero to the unfinished arm. Predictions and gold are also exported in HotpotQA format. To replay the earlier trial independently, extract a copy of `pilot.zip`, enter `hotpot-reader`, run `shasum -a 256 -c SHA256SUMS` and then `python validate.py`. Its original receipts retain their original assurance level.

## Score and review

Completed answers retain the v1 parser and scoring rules even for wrong or unseen citations. Other outcomes receive zero on all six measures. Only non-whitespace intersections with original sentences count toward benchmark support. Each touched sentence contributes its original title and zero-based index, deduplicated. Invalid spans, standalone titles and labels get impossible pairs. A malformed gold fact remains in the official denominator. The scorer flags it, leaves visibility unavailable and reports a second analysis on entire pairs without these defects.

The independent review credits only visible text. A legacy citation claims a whole sentence. An evidence citation claims the marked bytes. Its visible original title can identify the subject. A title alone cannot establish a relation, date or unresolved antecedent. Neighboring text can reveal a misleading omission but cannot fill a missing step. Alternative valid evidence can pass even if the benchmark annotators chose another sentence.

Give separate reviewers only `reviews/first.json` or `reviews/second.json`. Each packet independently shuffles all five arms for all 64 questions. Record a reviewer identifier, verdict, invalid flag, reasons for each link and a method guess. Save completed copies as `first-submitted.json` and `second-submitted.json`, then run the score command again. If needed, send only `third.json` to an independent adjudicator and save `third-submitted.json` before rescoring. Span length can reveal the method. We report agreement, guesses, failures and abstentions over all questions, supported answers over all questions and unsupported answers among issued answers. The audit cannot pass with missing ratings or zero issued answers.

The primary contrast is mean joint F1 for evidence minus matched. We also report evidence minus original, prefix and full, and matched minus original. Intervals use 20,000 paired question bootstrap draws with seed 1024. The additional effect includes the structured format and extra computation. A QA pass needs at least five joint F1 points of gain against matched, original and prefix, all three lower bounds above zero, and no exact-answer rate loss against any of them. Supported answers per question must be at least as high and unsupported fractions among issued answers no higher against those same controls. The larger-context comparison is descriptive. A prompt-only gain belongs to the prompt. The separate mechanical and report gates still apply.

## Full Oz report

Freeze the independent key before inference. It records one initiating conflict and one outcome per novel, allowed paraphrases and exact original byte ranges. The generation snapshot excludes the event definitions. The standalone preregistration and the trial both check the same pinned key digest. Run `freeze` after finalizing the reader. It includes the estimate and captures the build, archive and protocol.

~~~sh
python -m benchmarks.oz_evidence preregister .benchmarks/oz-independent
python -m benchmarks.oz_evidence freeze .benchmarks/oz-study
python -m benchmarks.oz_evidence run .benchmarks/oz-study
python -m benchmarks.oz_evidence score .benchmarks/oz-study
~~~

The local trial requests fourteen ordered sections of about 60 words each at 8,192 tokens on one slot, with a 4,096-call and 48-hour ceiling. An earlier tokenizer measured 786,944 source tokens. At a prior CPU rate of 38 seconds per 3,880-token extraction, three to six source-equivalent passes would take roughly 6–13 hours before extra work and machine contention. There is no automatic rerun. Before dispatch the harness verifies the pinned
weights and native libraries, then renders and checks a synthetic two-page
report with the same tools used for scoring.

Scoring first verifies the trusted journal. An independent replay reconstructs all 3,404,273 original bytes from accepted model payloads in order and rehashes each of 341 chapters. The scorer then renders the exact approved paragraphs with citations separate. XeLaTeX with TeX Gyre Pagella and Poppler must be installed. The checks enforce two US Letter pages, 11-point text, one-inch margins, readable glyphs and textual agreement. Scoring preserves the first validated PDF, both page images and the citations.
The review forms and accepted judgments bind their hashes. A changed file
invalidates the audit. Send each independent reviewer the two rendered pages, report, citations and their own shuffled form under `review/`. Use the same submission names and adjudication process as for QA. A pass requires all 28 events supported, every material claim supported, no contradictory attribution and positive judgments of chronology, causality, coherence and layout. Any missing check or resource stop fails the gate.

### First full Oz result

Reading `22065afd02dc962a3788eff5109012c4` passed the independent delivery
check and failed the report gate. The 345 original reads reconstructed
all 3,404,273 bytes in order. All 341 chapter hashes matched. None of those
reads matched the museum refusal wording. However, 56 started with “I can
help”, “Here is”, “I'll write” or “I'd be happy”. Ten such openings occurred
among the 24 reads of the first book. These are retrospective text counts.

The first book's event reviewer voted YES on all 24 initial notes. The
second note described the requested format instead of recounting an event.
The first merge combined it with the third note and produced another
introduction. The merge reviewer voted NO. The reader stopped at section 1
with an incomplete diagnostic. No report or PDF was published. There is
no claim accuracy score and no blinded report judgment. None of the 28
required events received credit.

The 392 calls used 941,616 input tokens, 15,676 generated tokens and
11,847.677 seconds on one slot with four CPU threads. Every call had a
receipt. Peak resident sizes were 5,169,430,528 bytes for the worker and
60,080,128 bytes for the controller. External API cost was zero.

### Timing check before the refusal changes

On the same excluded development item, the last pre-change profile
(`v2-profile-12`) reproduced all seven answers and joint scores in the
conflict-scope recheck. It took 820.128 seconds for 168 calls with no
missing usage receipts. The evidence arm took 225.258 seconds and scored
0.5714. Full context took 26.999 seconds and scored 1. The mean per-arm
times projected 16.81 hours for 640 trials. We prepared the panel but did
not dispatch it. Its reader predates the handling of declined notes. We
retained it for comparison with the subsequent study's question selection
and order. No panel questions or gold answers were used for development.

### Frozen evaluation profile

We used revision 15 (`v2-profile-14`). The seven development arms on
the excluded item used 168 calls in 667.984 seconds. Every call had a
receipt. The evidence arm and the arm without the challenge both scored
0.5714 joint F1. Without retrieval it scored 0.5. Full context scored 1.
The original, matched and prefix controls scored 0. This is a single
development item.

The new forecast for 640 trials was 14.52 hours on one four-thread CPU
slot, with a 64-call cap per hierarchical arm and 25,088 calls at most.
External API cost was zero. Before launch we compared the new and earlier
manifests. All 128 question IDs, the 1,041 exclusions, 64 audit IDs and
640 scheduled trials matched in order. The subsequent changes to partial
coverage review apply only to sectioned reports and are outside the frozen
answer comparison.
