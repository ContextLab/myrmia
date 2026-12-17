# First evidence reader review, archived

For the current implementation and trial results, see the [implementation record](core-implementation.md). This review describes the first experimental build. The two clean design reviews in [the evidence plan review](evidence-review.md) and [the Lean review](lean-review.md) cover the design only. Keep all release and efficacy claims open.

## Reproduce the small trials

From the checkout, use a fresh process for each native boundary test. The boundary tests use the matching local native build and GGUF directly. The end-to-end reader provisions missing components on Start. All model calls in these trials ran locally on CPU.

~~~sh
python -m unittest discover -s tests -p 'test_evidence.py'
python -m benchmarks.prefill 1
python -m benchmarks.prefill 2
python -m benchmarks.evidence cross 2
python -m benchmarks.evidence B 2
~~~

The two-slot boundary trial synchronized the workers between batches. In both trials the 317-token prompts were accepted. Altering one evaluated token while retaining the submitted prompt caused rejection on read and merge. These observations assume a trusted native library.

The photograph case asks for the birthplace of the photograph's owner. Only document 1 identifies Mira as the owner. Only document 8 identifies Helsinki as her birthplace. With a 1,024-token context, the v4 reading `d1d0476c61fc4d71102ac26ca9e998cf` used 21 calls with 2,953 total prompt tokens and 109 sampled tokens including end markers. The largest prompt had 273 tokens. All eight file occurrences and all 198 source bytes reached accepted reads. Eight reads fed four merges, then two merges and a root writer. The full source inquiry returned NONE. The independent task-term pass and initial reads kept the two facts. The answer cited exactly the two original ranges.

~~~text
Helsinki

Sources
- 1. 0.txt · bytes [0, 31)
- 8. 7.txt · bytes [0, 38)
~~~

The complete input of this small smoke test would fit in one context. It exercises hierarchical delivery, not the much larger museum-shipment acceptance test. Lean 4.24.0 checked the finite interval theorem and its specialization to each occurrence for the authenticated run. The proof inputs are Python projections. The scope excludes model attention, reasoning, handoffs, closure, paging and publication. From a stopped demo controller, repeat the check with the ID printed by the benchmark.

~~~sh
python -m myrmia.lean --state .benchmarks/evidence-build/demo-cross --reading READING_ID
~~~

## Findings and corrections

| Independent review | Finding | Check or correction |
| --- | --- | --- |
| Astra 1 | Serving an archived result could bypass updated validation | Use one validation path for API, board, download and replay. Version the format. |
| Astra 1 | A repeated candidate lost its opponent after a later silent challenge | Preserve scoped objections and link the original comparison on abstention. |
| Astra 1 | A duplicate in the task could masquerade as a consumed passage | Rebuild the complete template, boundaries, input sequence and grammar. Inject a prompt with the evidence field emptied. |
| Astra 1 | Cancelled startup could start a second installation phase | Check authorization before each phase, each download block and cache promotion. Terminate a cancelled package build. |
| Astra 2 | Empty or Markdown-only answers and repeated report sections could publish | Reject empty and reserved responses, render the exact plain evidence artifact and withhold duplicate sections. The general reader retains Markdown. |
| Astra 2 | A source set could be changed before dispatch | Bind scheduled proposal inputs separately and compare coverage against the checked union. |
| Astra 2 | Inconsistent document ordinals and cancellation during decoding | Include one-based ordinals and filenames in evidence prompts. Check a shared cancellation flag between native batches and generated tokens. |
| Astra 3 | An empty-file citation could stall indefinitely | Disallow empty or whitespace-only support while still crediting the original file read. |

Earlier freight builds proposed East for a class B load even though only West accepts that class. Some checks incorrectly endorsed a restatement or reversed an earlier failure after reordering sources. The pilot now blocks restatements and repeated objections. A strict superset of original evidence can reopen a previously insufficient claim. The third build withheld its answer after 33 calls, which still fails the positive case.

The latest class B run (12cda20139a426197367cd92bd339f96) also **failed**. In 27 local calls it read 4,301 bytes and the checker received the first clause from each of the eight parts after transitive numbered references were followed. The verifier model accepted East despite East accepting only class A. The independent expected outcome is West. The development harness returned a failing exit status. This is a case where successful structural replay and even complete citations coexist with an incorrect answer.

Further independent reviews exposed problems with stopping tokenization, recovering from malformed replies, preserving another reading’s live worker on a failed resume, displaying unverified error text or counts, and conflating raw model verdicts with the controller’s disposition. The implementation now validates replies before accepting them, checks status before tokenization, verifies progress and retained assertions on replay, and displays the accepted decision and check IDs. A verified diagnostic keeps earlier conflicts and their source links even if the model changes its answer or becomes silent. Model-supplied bracketed references and nonprinting line separators are rejected. The evidence artifact uses the same plain text in the viewer and download.

The missing-glossary trial `1c532bdc03809c7a2492855964f9ae83` finished unresolved after 18 calls with a missing Part 8 diagnostic. It cited the passages in parts 6 and 7 that request that part. There was no answer. The test used the controller’s explicit numbered-reference scan after all seven original reads and the full question search. This demonstrates a bounded lexical check, not discovery of arbitrary implied dependencies. The finite Lean interval check succeeded on this run and the class B failure too.

Later reviews caught splits between headings and bodies, false activation of unrelated sections, missing anchors in the user question, and a first packet too large after labelling. Tests now go through actual staging for these cases. The on-demand installer checks a staged package before publishing it and can replace an incomplete cache entry. A mocked installation exercises that recovery. A clean-machine portable build is still unverified.

Wrapped text and report outlines also received dedicated tests. The paragraph boundary rule applies to numbered and unnumbered text. A soft wrap after “See” cannot define a new section, and an outline can suggest retrieval terms without manufacturing a mandatory section or keyword. The same mandatory scope is reconstructed from the submitted user task during replay.

## Local validation

The test suite ran 390 tests with 14 skips and no failures, including 36 focused evidence tests. The wheel built offline and contains the reader, static assets and Lean source with no new mandatory package dependencies. The local board API served all 21 turns in pages, returned the two cited originals, and kept the unresolved diagnostic separate from the answer. The browser host was unavailable and Chromium failed to launch on this Mac. Browser rendering and clicking the downloads still need visual validation.

## Independent implementation verdict

Astra reviews 18 and 19 found no additional material defect within the documented pilot scope. Both ran all 36 offline evidence tests. The parent separately ran the real model, checked Lean and served both examples from the installed wheel. Review 5 provided interim findings and did not finish. It was not counted as a clean review. The two final reviews do not approve promotion or establish general task accuracy.

Combined SHA-256 of sorted file checksum lines for the reviewed implementation and tests is `6c55f86bc8a3a5983e40161d1fb17aecfa629d14ee0515c404dabedf007440d6`. The set comprises the reader, evidence coordinator, native adapter and worker, ledger, Lean driver and theorem, board backend and complete HTML and JS, evidence and prefill benchmarks and focused evidence tests.

## Historical gates at the end of the first review

See the [current implementation record](core-implementation.md) for subsequent work.

At the end of that first review, the prototype had only demonstrated a short reading. It lacked the full typed reader, dependency diagnostics, shared requests, long reports and large anchored replay. The [implementation record](core-implementation.md) now tracks each of these, the oversized museum experiment and the blinded HotpotQA comparison against the [plan](evidence-integration.md) and [Lean addendum](lean-ledger.md). Use the record for current results.
