# Did Myrmia help Qwen answer questions about short papers?

**No clear advantage on these 12 QASPER training papers.** Myrmia returned seven answers. Direct Qwen returned twelve, nine in the requested format. Average answer and evidence scores were a little higher for Myrmia. Every paired interval included zero. The blinded readers judged two Myrmia answers and six Direct answers fully supported. Neither method achieved the [planned success criterion](../short-papers.md) on any paper. Myrmia took 3.5 times as long.

[Explore a real failure step by step](walkthrough.html) or [inspect the measurements and frozen assignments](results.json). Open the HTML locally to navigate the calls. Commentary is optional. The walkthrough uses the separate synthetic smoke example. It contains the actual user message, all 32 product events, three Myrmia calls and one separate Direct call. The internal IDs are shortened. Each payload and visible reply was checked against the recording in Chromium at widths of 390 and 1,280 pixels.

## The failed smoke check

Both Direct and Myrmia’s writer found the right number of seats. Both wrapped JSON in Markdown. The verifier repeated the answer instead of giving a verdict. The user got a PromptError and no file. Neither route provided gradeable JSON. The first launcher also stopped because it required a returned answer after the transport checks had already passed. The complete smoke attempt used one empty load and four calls, 968 input tokens including 30 cached and 169 generated, about 11.8 seconds including setup.

The [amendment](../short-admission.md) records this failure and why a product error needs to be measurable. We preserved all eight files from de844f5, including both captures. We did not rerun the example or create the missing success marker. The separate launcher at 7e78e60 checked every original digest, the ordered assignment and the original nine policy and code hashes before measuring. No model reload was needed. Setup after admission took 0.073 seconds. The launcher cannot start the same observation twice. No product, worker, prompt, evaluator or scoring rule changed.

## What was measured

The [QASPER protocol](../../published-benchmarks.md#3-qasper--finding-support-in-research-papers) uses the [authors’ evaluator](https://github.com/allenai/qasper-led-baseline/blob/afd0fb96bf78ce8cd8157639c6f6a6995e4f9089/scripts/evaluator.py). This development study used a separate subset of training data. It excluded all twelve reserved pilot papers. Among 876 remaining papers, 144 fit the length rule. We chose twelve by hash and one question per paper by hash, before inference. Every request included the original question, answer contract and full rendered text with paragraph IDs and captions. Lengths ranged from 6,791 to 15,472 characters. All had an abstract and a title. The papers contained 311 paragraphs and 59 captions. No images were provided. The shorter texts and single model limit generalization. The 3B pilot and validation split remain separate.

A single local Qwen4 35B worker served both conditions with reasoning disabled. Six papers went to each method first. Direct received one user message, temperature 0.2 and a 4,096-token limit. Each Myrmia request used a fresh state and ordinary Client.ask with that worker as the sole model, automatic planning, up to 16 calls and ten minutes. We did not intervene, retry a failed request or replace any outputs. This compares two user experiences with unequal budgets. It cannot isolate the effect of delegation.

### Native scores

All 12 assigned questions were attempted in each condition. Missing or malformed answers received zero. F1 measures overlap with human references. Answer F1 compares normalized tokens. Evidence F1 compares cited paragraphs. Text-only scoring excludes figures and tables from both sides. Full scoring retains them. We used the original JSON parser without removing code fences, changing IDs or correcting text.

| Mean F1 | Direct | Myrmia | Myrmia minus Direct | Paired 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Answer | 0.126 | 0.178 | +0.052 | −0.007 to +0.126 |
| Text evidence, primary | 0.363 | 0.400 | +0.037 | −0.090 to +0.194 |
| Full evidence | 0.349 | 0.358 | +0.010 | −0.124 to +0.171 |

Intervals resample twelve whole paper pairs with replacement 10,000 times using seed 37. Differences use unrounded scores. Six pairs produced valid answers on both sides. Direct had five partial and four zero answer scores among valid replies. Myrmia had six partial and one zero. Neither had a perfect answer, so neither had a perfect answer paired with incorrect evidence. Both had two perfect text evidence scores. Full evidence was perfect twice for Direct and once for Myrmia. Each question had one reference. One was unanswerable and both predictions were missing for that question. Two reference evidence lists were empty. One of 18 distinct gold passages had no matching address. One reference relied on a figure for which only the caption was available. One passage had two addresses. No valid response repeated or invented an evidence ID.

### Independent support check

We shuffled all 19 returned answers without method labels. Two fresh model reviewers split the set, and a third independently checked all 19 for consistency. All judgments were fixed before looking up the arm. They read the question, supplied paper and response, checking every claim against cited passages and allowing a justified abstention. They ignored presentation fences for this separate check. These were model judgments, not human annotations.

| Both reviews found full support | Direct | Myrmia |
| --- | ---: | ---: |
| Among delivered answers | 6/12 | 2/7 |
| Also parseable, among all assigned | 4/12 | 2/12 |
| Also perfect Answer and text Evidence F1 | 0/12 | 0/12 |

Two supported Direct answers were fenced. Some longer correct explanations had little word overlap with a short reference. Conversely, a correct headline could come with an unsupported detail. Reviewers agreed on every positive judgment. Three disagreements, one Direct and two Myrmia, concerned a negative versus an uncertain interpretation. They involved the meaning of accuracy or the unit of supervision. A fourth answer was uncertain in both reviews. We retained the disagreements and gave none credit as fully supported. No judgment changed the native scores.

## What the calls show

| Method or Myrmia role | Calls | Input tokens | Cached input included | Generated tokens |
| --- | ---: | ---: | ---: | ---: |
| Direct | 12 | 31,681 | 195 | 1,257 |
| Planning | 12 | 34,177 | 2,481 | 1,940 |
| Solving | 12 | 33,501 | 221 | 1,197 |
| Verification | 14 | 41,289 | 2,649 | 1,034 |
| Repair | 1 | 2,568 | 19 | 45 |
| **Myrmia total** | **39** | **111,535** | **5,370** | **4,216** |

Direct took 62.15 seconds and Myrmia 216.50 seconds. The full observation took 283.72 seconds including checks. The local service charged zero dollars. Separate reasoning counts were unavailable. Cached input is part of total input. These counts do not estimate energy or compute savings.

Every one of the 51 calls contained its full request exactly once. All finished with a normal stop. No output hit the token cap. Myrmia retained 12 or 13 calls on every paper. Five plans yielded no parsed fields. Two runs assigned one child each and failed before the parent could produce an answer.

* Three checkers answered the paper question instead of issuing a verdict. Two of these failures were on child tasks.
* One rejection led to a repair asking for clarification. The unattended attempt stopped there.
* One approval offered a one-word ID where the evidence check required a multiword source excerpt.

The seven returned strings matched the reopened artifacts. Two of those runs needed an additional verification call, one for a recheck and one after a shared note. An independent audit checked all internal traces, roles, receipts, timing, totals and delivery. A separate replay of the evaluator matched all 24 captures, both evidence views and all intervals. The audit used recorded public messages and reconciled observations. It had no independent raw network log.

### What to change next

Three failures happened while the checker had the full paper, available time and spare calls. Test whether keeping the checker’s role separate from the original question helps it issue a valid verdict. Measure false approvals on unsupported answers alongside correct delivery. These observations do not establish that changing the prompt will work or that allocation is solved.

For reproduction use [the assignment and observer](../short-papers.md) and the [recorded amendment](../short-admission.md). The public JSON includes the selected paper and question IDs, prompt and paragraph mapping digests, software revisions, checksums and aggregates. The source texts, generated paper answers, blind mapping and full traces remain private. An independent repetition needs its own output directory and a separate protocol. The original smoke gate would stop again on a missing answer.
