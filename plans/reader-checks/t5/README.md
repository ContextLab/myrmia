# T5 · Textile and radio checks

## Radio revision 28 offline checks

**The live failure is open.** A scripted worker now demonstrates a successful correction with the original evidence. No model generated this answer. The frozen radio check still requires the literal wording “eleven minutes” and exactly the three supporting sentences.

| Turn | What the scripted worker saw or returned |
| --- | --- |
| 26 | The writer received units 14, 2, 16, 29 and 19. It deliberately returned three fields for one duration and cited 14 and 19. |
| 27 | We supplied a deliberately overconfident SUPPORTED vote. The controller rejected the draft. |
| 28 | The corrective writer received the same five original passages in the same order. Its instruction contained no draft or answer. It returned “eleven minutes” with units 14, 2 and 29. |
| 29–33 | The support check used the three selected passages. Three challenge pages covered all 30 originals. The final field review returned MATCH. |

The [test](../../../tests/test_answer_repair.py) captured the worker receipts separately and used the existing observer to verify ten conditions. They cover the claim, citations, display, challenge, terminal status, receipts, inputs and merge handoffs, byte counts, depth and replay. All ten passed with 34 scripted calls including the probe. The tree processed 5,448 bytes across ten files and reached four merge levels. The checked Markdown began with the following text.

```text
eleven minutes

Sources
- 5. 4.txt · bytes [176, 349)
- 1. 0.txt · bytes [183, 390)
- 10. 9.txt · bytes [187, 370)
```

With the **CONTRADICTED** vote from the failed live attempt, the immediate corrective turn was ineligible and the scripted control ended unresolved. Removing any one of the three links also prevented publication. The new grammar blocks the original three-field construction during native generation. A correctly shaped answer can still cite the wrong sources or receive a negative vote. Only a fresh live check can show what this model actually does.

Run `MYRMIA_CPU_THREADS=4 .benchmarks/instances/env/bin/python -B -m unittest tests.test_answer_repair` to repeat the scripted controls. The test uses an approximate tokenizer. Its call count and page boundaries are specific to this fixture.

## Radio revision 27 live retry

**Failed.** Llama 3.2 3B and the ordinary reader returned `unresolved` with diagnostic `insufficient`. The user received no answer or citations. The [original radio failure](#radio--stopped-on-a-missing-unit) published a bare number. This retry withheld two malformed proposals. The task requires a correct published duration with exactly three supporting sentences, so abstention fails. Accepting equivalent number spellings would leave this outcome unchanged.

The [contract](ordinary-radio-r27-contract.json) matches the previously reviewed candidate on build `774e443e7657`. The [redacted record](ordinary-radio-r27.json) has SHA-256 `dc39830a4c2485afff2b4ac051eb76a67f07406b446dea490241837b5e47653c`. The first 26 trace entries up through the search are identical to the original record. This comparison covers the recorded hashes, handles, states and token counts. The first difference is the answer call at sequence 26. Its five input handles were unchanged.

| Sequence | Observed behavior |
| --- | --- |
| 1–25 | Ten reads covered all 5,448 bytes. Ten merges and a root consumed the children over four levels. The planner and three search pages followed. The charged probe is sequence −1. |
| 26–27 | The writer saw all three required sentences among units 14, 2, 16, 29 and 19. It produced three semicolon-separated values for one duration field. One value matched a correct duration spelling. It selected 14 and 19, omitting the interval selection in 2 and the original duration in 29. Unit 19 describes a sound effect. The support verdict was CONTRADICTED. |
| 28–39 | Three intermediate proposals selected [6, 7], [21, 22] and [26, 28]. The first and third passed support and each received a challenge scan over all 30 units. The middle one failed support. No accepted intermediate cited unit 29. |
| 40–41 | The second writer received two intermediate premises, with the root as a scheduling parent only. The writer selected only premise 35, based on an unrelated relay and an archive timing procedure. It again gave three values. The inference vote was SUPPORTED. The measurement check found no valid binding and blocked publication. No final field review was reached. |

The controller checked all 42 prompt digests after closing and reopening the ledger. Replay matched, and the Markdown endpoint refused the download before emitting any headers or bytes. The post-run annotations about proposal shape and evidence visibility are local audit results. Private drafts, prompts and authentication material are absent. The public record alone cannot repeat the authenticated replay. The passing challenge check covers intermediate facts. It does not imply that a final answer passed review.

Eight of twelve checks passed. Claim, display, published support and status failed. The run took 157.853 seconds including in-run replay, using 42 of 64 calls, 15,084 input tokens, 667 generated tokens and 20,448 reserved tokens. Peak reservation including margin was 915 of 1,024. Across 604 samples, aggregate RSS peaked at 4,377,673,728 bytes and private disk at 6,422,528 bytes before export. One local slot used four CPU threads with zero external spend. No further attempt or benchmark ran.

The revision 27 [writer instruction](../../../myrmia/answer_fields.py) requested semicolon separators even when the question asked for just one value. Its [response grammar](../../../myrmia/evidence.py) permitted them and the parser treated them as field boundaries. This explains how the shape was allowed. It cannot establish why the model selected those passages. The [revision 28 design](../../answer-repair.md) addresses field count, original evidence and necessary links.

## Revision 23 passed the authorized retry

**Lethmere Mill** was published with citations to exactly the three required sentences. The final review recorded one requested field, “Which mill”, and returned MATCH. The controller checked 5,175 source bytes and four levels of handoffs, then checked all 30 original units for counterevidence. Support and the three contradiction checks passed. We verified the approved text and citations again after closing and reopening the private ledger.

The [retry contract](ordinary-weave-r23-contract.json) pins build `455c19eb27d7`. The [redacted record](ordinary-weave-r23.json) includes all twelve checks, each prompt digest and source and parent handles, the field result and the offline replay. Its SHA-256 is `72ecfa57e9fe7c85cbef0c5944f2470bf58ce2dc00a6aef4576e1ffc61a81d07`. This is an individual correctness check for one previously seen question. It gives no estimate of general accuracy.

The run used Llama 3.2 3B locally with one 1,024-token context, 60% evidence space, four CPU threads and greedy decoding. It finished in 115.426 seconds with 35 calls including preflight, 11,617 input tokens, 401 generated tokens including termination, 16,057 reserved tokens and no external spend. Maximum per-call reservation including margin was 822 tokens. Across 446 samples, peak measured aggregate RSS was 4,374,626,304 bytes. The private directory peaked at 6,361,088 bytes before export. Replay confirms the reader followed the recorded procedure. Natural-language interpretation remains a model judgment.

A fresh Astra reviewer checked the contract, raw byte offsets, rendered publication and 18 prompt hashes for each attempt. The first 34 trace entries were identical. The final field check was the only changed prompt. The reviewer reproduced acceptance and withholding with scripted replies and passed 71 offline tests. Live authentication and the post-close audit required the private ledger and were performed by the local controller.

## Original failure on revision 22

The ordinary reader withheld a correct, supported answer. The test required a complete, visible answer with exactly three citations. **This is a failure.** The linked scheduler has not run.

The [frozen contract](ordinary-weave-contract.json) identifies build `13b37c2ab211`. The [redacted trace](ordinary-weave.json) contains prompt hashes, receipt counts, source and parent identifiers, checks, costs and a post-stop audit. It omits the private draft, raw replies other than the five verification decisions, keys and authentication material. The original signed ledger remains local. The redacted trace alone cannot reproduce cryptographic replay.

### What happened

The [fixture](../../../benchmarks/hard_cases.py) asks which mill spun the yarn used for the weft of the wall hanging that won the Tern Medal at the third Veylin Fold textile fair. The expected answer is **Lethmere Mill**. Three sentences are necessary. File numbers below count from zero, as in the original fixture. The byte ranges include trailing paragraph separators.

| Step | Source unit | File and bytes | Fact |
| --- | ---: | --- | --- |
| Identify the winning work | 29 | 9.txt [182, 354) | Soundings at Lorn won the medal at the third fair. |
| Identify the weft | 14 | 4.txt [163, 344) | The entire weft of the finished work was Briar Sound. |
| Identify the producer | 2 | 0.txt [164, 327) | Lethmere Mill spun all Briar Sound linen yarn. |

The trace uses logical sequence numbers. The charged probe has sequence −1.

| Sequence | Observation |
| --- | --- |
| 1–21 | All 5,175 bytes reached ten accepted reads. Ten intermediate merges and one root consumed their children over four levels. |
| 22–25 | Planning and three search pages covered all 30 source units. |
| 26–27 | The candidate and all three selected sentences matched the independent oracle. The support check returned SUPPORTED. |
| 28–33 | Three challenge pages covered all units. Each comparison returned NO to the contradiction question. |
| 34 | The completeness check returned NO. Its 335-token input contained the expected answer on the first evidence line and all three original supporting sentences. No field was identified as missing. |

The [reader](../../../myrmia/evidence.py#L1400) turns a single negative completeness vote into an incomplete diagnostic. [Replay](../../../myrmia/ledger.py#L1503) requires the same outcome. Closing the controller and replaying the ledger again confirmed that the user saw no answer. The publication checks for the answer, citations and display therefore failed. The post-stop audit examined the private candidate separately and awarded no completion credit.

The model supplied a binary judgment without a reason. We can locate the false negative but cannot establish why it voted that way. The final prompt combines a request for a short answer with instructions to judge completeness. There was no observed refusal or truncation on that turn. The largest reservation in the run including the margin was 822 of 1,024 tokens.

### Original cost and proposed correction

The check used 35 of 64 calls, 11,522 input and 401 generated tokens including termination, with 15,962 tokens reserved. Elapsed time including replay was 113.799 seconds. Across 442 samples the highest measured aggregate RSS was 4,375,150,592 bytes. Private disk use peaked at 6,361,088 bytes before export. External spend was zero.

The next correction should make the reader record the requested fields separately from the supporting chain. A negative coverage judgment should identify a specific unfilled field or remain unresolved. Check it against the original task, the field bindings and the verified response. Require an independently demonstrated scope error or new distinguishing evidence to reverse a substantive objection. A repeated vote alone cannot clear it. Replay must reconstruct the basis for that decision. Test a correct bare name, a missing second field, an unsupported second field and a wrong referent before another authorized live attempt.

## Changed textile binding on the ordinary scheduler

**Orven Wick Mill** was published with exactly three citations. The question was unchanged. One occurrence of Briar Sound in the description of the finished weft became Briar Shoal. The new answer had to follow the actual spinning record for that yarn. The reference to a model of the spinning room remained a distractor.

| Unit | File and bytes | Evidence |
| --- | --- | --- |
| 29 | 9.txt [182, 354) | Soundings at Lorn won the third fair's Tern Medal. |
| 14 | 4.txt [163, 344) | Its entire weft consisted of Briar Shoal. |
| 4 | 1.txt [0, 171) | Orven Wick Mill spun the entire run of Briar Shoal. |

The [contract](ordinary-weave-changed-contract.json) and [redacted record](ordinary-weave-changed.json) identify build `652bf6cb3114`. The catalogue and tests now include additional individually priced fixtures. This case passed all twelve checks including 5,175 bytes, four levels of merges, a full challenge, answer, citations, publication and replay. The field verdict was MATCH. A fresh controller verified the published result after closing and reopening.

The 35 calls took 115.711 seconds. The tally was 11,723 input tokens, 402 generated tokens including termination and 16,163 reserved tokens, at most 822 in any context including margin. The 448 samples measured up to 4,376,936,448 bytes aggregate RSS and 6,361,088 bytes of private disk before export. External spend was zero. The redacted record digest is `e67f2039a1f3337212c93e466b42ccd1c5086f9137d28e5c2edb114830f34f39`.

## Radio · Stopped on a missing unit

[Revision 25 offline update](../../relationship-reader-progress.md#t5--quantity-equality-and-quotations) accepts both “11 minutes” and “eleven minutes” for the same evidence. The original run below omitted the unit entirely and remains a failure.

**The reader published “11”. The required answer was “eleven minutes”.** The question asked how long the original broadcast ran without naming a unit. A bare number is ambiguous. The frozen oracle also requires the source wording, so even “11 minutes” would fail its exact answer check. Both the approved claim and visible-answer checks failed. After trimming the two trailing newline bytes in each citation, support matched the three required sentences exactly. The table shows the published byte ranges including those separators.

| Unit | File and bytes | Required fact |
| --- | --- | --- |
| 14 | 4.txt [176, 349) | The Ash Orchard was adapted for radio as A Map of Ashes. |
| 2 | 0.txt [183, 390) | Its premiere used The Borrowed Bell during the interval. |
| 29 | 9.txt [187, 370) | The original broadcast of The Borrowed Bell ran for eleven minutes. |

The [contract](ordinary-radio-contract.json) and [redacted record](ordinary-radio.json) identify build `652bf6cb3114`. Record SHA-256 is `8693bf5e67740c5803450b5d0e6980e39e4070d473cc3f04e7cef35bde6d34eb`. The controller reopened the ledger and confirmed the published text. The reader marked the run complete. The independent acceptance check failed and stopped this stage.

The private trace shows that turn 26 received the original duration phrase and produced 11. The writer instruction requests a bare value. At turn 27 the support checker had the same duration phrase and marked 11 supported. Turns 28–30 challenged the proposal against all 30 units. Turn 31 found no contradiction. At turn 32 the reviewer had the duration phrase and recorded MATCH for “How long”. The field instruction explicitly allows bare numbers and has no requirement for units. These observations locate the omission and missed checks. They cannot establish why the model made that choice. The renderer reproduced the approved claim. No refusal, missing passage, wrong remake citation, truncation or budget stop explains this failure.

The run covered 5,448 bytes and four merge levels in 33 calls and 113.221 seconds. It used 10,769 input and 531 generated tokens including termination, with 15,177 reserved tokens. Peak per-call reservation including margin was 827. Across 437 samples, aggregate RSS reached 4,377,542,656 bytes and private disk reached 6,361,088 bytes before export. External spend was zero.

The initial proposal after this failure was to bind the measurement to its original expression and require the source spelling for an exact answer. Revision 25 corrects the latter requirement. Only an explicit quotation requires the original wording. Explicitly requested units, conversions, ratios, unitless counts and ambiguous or competing quantities need separate controls. Never supply a missing unit by guessing. The [later authorized retry](#radio-revision-27-live-retry) preserved the original oracle.

## Radio revision 27 offline checks

The [unsigned candidate contract](ordinary-radio-r27-contract.json) has SHA-256 `05e41eaed4fef9c01300f983bae930f5a7d1810d16ac70716d4381ba0c5acc32`. Only the build and prompt generator digests differ from the original contract. The fixture, literal oracle, sampling, hardware environment and limits are unchanged. The installed weights and six local backend libraries matched the pinned SHA-256 values. This file grants no permission to run the case.

We replayed three scripted variants through the reader and requested the Markdown download. Each covered all 5,448 bytes across ten files and reached merge depth four. Both published answers cited the same three required sentences. Their downloads matched the approved text byte for byte.

| Scripted proposal | Reader | Markdown bytes | Frozen literal checks |
| --- | --- | ---: | --- |
| 11 | Withheld | No headers or body | No published answer |
| 11 minutes | Published | 113 | Claim and display fail |
| eleven minutes | Published | 117 | All ten observation checks pass |

A correct numeral with its unit can still miss the literal oracle. Record that outcome as a failure under the frozen contract and report semantic equivalence separately. The scripted worker uses a synthetic tokenizer and supplies the evidence selections and answers. This checks the reader, replay and downloads. It provides no evidence of live model behavior, native prefill or metering. The previous live failure stands.

To reproduce from the repository root with the test environment, run the following in a Python interpreter with assertions enabled.

```python
from io import BytesIO
from unittest.mock import patch
from benchmarks import prose_check
from myrmia import evidence_views
from tests.test_measured_answers import Measurements

observe = prose_check.observe
seen = []
references = (
    "\n\nSources\n- 5. 4.txt · bytes [176, 349)"
    "\n- 1. 0.txt · bytes [183, 390)"
    "\n- 10. 9.txt · bytes [187, 370)"
)

def inspect(reader, rid, view, *args):
    record = observe(reader, rid, view, *args)
    assert sum(record["credited"]) == 5448 and record["depth"] == 4
    assert record["checks"]["bytes"] and record["checks"]["replay"]
    data, headers = BytesIO(), []

    def receive_headers(name, mime, size):
        assert not headers and not data.tell()
        assert type(size) is int and size > 0
        headers.append((name, mime, size))

    def receive_body(chunk):
        assert len(headers) == 1 and isinstance(chunk, bytes) and chunk
        data.write(chunk)

    try:
        evidence_views.download(reader, rid, "markdown", receive_headers, receive_body)
    except ValueError as exc:
        assert str(exc) == "No published answer" and not headers and not data.tell()
        assert view["status"] == "unresolved" and view["answer"] is None
        seen.append(None)
    else:
        assert headers == [("answer.md", "text/markdown; charset=utf-8", data.tell())]
        assert data.getvalue() == view["answer"].encode()
        seen.append(view["answer"].splitlines()[0])
        assert data.getvalue() == (seen[-1] + references).encode()
        assert data.tell() == {"11 minutes": 113, "eleven minutes": 117}[seen[-1]]
    print(seen[-1], record["status"], sum(record["credited"]), record["depth"],
          data.tell(), [k for k, ok in record["checks"].items() if not ok])
    return record

with patch.object(prose_check, "observe", inspect):
    Measurements("test_source_chain_through_final_review").debug()
assert seen == [None, "11 minutes", "eleven minutes"]
```
