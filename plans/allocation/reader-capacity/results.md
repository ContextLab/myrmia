# One paper, four verified runs and a timeout

**Myrmia delivered one supported answer in three completed attempts.** Direct Qwen also delivered a supported answer. The fourth Myrmia attempt stopped during a reader call and failed the final service check. It has no grade. This is one QASPER v0.3 **training** question about interpretive bias, paper 1806.11322. It provides an example of recovery and an example of a timing failure. It cannot establish an improvement over direct Qwen or a benchmark-wide score.

[Measurements and receipt digests](results.json) · [Protocol](live.md) · [Grading](analysis.md) · [Offline checks](README.md#reproduce-the-checks)

## Follow the successful run

On the collection machine, open `.benchmarks/reader-capacity/walkthrough.html` and choose **96 KB · shared pool · 0-W**. The link fragment is `#0-W/0/start`. Start with **Original request** to read the full benchmark question, JSON requirement and attached paper. Use **Next** for each call's inputs, response and changes. Click **Go to exact prompt** for the messages in order. Open a byte range, instruction block, draft or receipt to see its contents. Select **Caller outcome** to download exactly what the client received. The recording works offline.

Every call used `qwen4:35b-a3b-dflash2-nvfp4` with a 262,144-token context. Myrmia generated the node instructions. No operator intervened. The model received text commands where shown, with no native function definitions. No shared note was saved.

| Call | What happened |
| --- | --- |
| 1 · Planner | The initial sample covered bytes 0–3349. Qwen requested a read from zero. The workspace returned bytes 0–1023 again. |
| 2 · Planner | Qwen answered the question. Myrmia recorded no usable proposal and assigned one section reader and the parent task with 14 calls left. |
| 3 · Reader | The whole 79,164-byte paper fit. The prompt requested plain text. Qwen sent a JSON answer. The local check accepted a 927-byte summary and made it available to the parent. |
| 4 · Writer | The prompt included the summary and 18 source excerpts. Qwen wrote prose and a proposed read. No file read ran. Myrmia saved a draft, rejected its format and released the review reservation. |
| 5 · Revision | Qwen received the local feedback and returned a JSON answer with 15 evidence IDs. Myrmia sent the revised draft for review. |
| 6 · Reviewer | Qwen tried a listing with an array instead of an index. Myrmia rejected it, returned no source and granted another call. |
| 7 · Reviewer | Qwen returned PASS. Myrmia published the revision and delivered it to the client with nine calls left. |

The planner and reviewer each received a continuation. **No reader borrowed a call in this run.** Pooling also changed the prompts. The planner's original instructions said 13 optional calls, while the balances at dispatch were 12 and 11. The final reviewer still saw the earlier 10 in its messages when 9 remained at dispatch. The walkthrough preserves both records. An instruction can be stale by the time a model reads it.

## Compare what reached the caller

Each Myrmia submission had 16 calls and ten minutes. Direct Qwen received the same instructions followed by the paper inline, with one call, 4,096 generated tokens allowed and 180 seconds. The table follows collection order. Each closed row covers the same single question. Native full and text-only scores agreed.

| Run | Calls | Seconds | Input tokens (cached) | Generated | Caller result | Answer F1 | Evidence F1 |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| A · 12 KB local | 9 | 49.327 | 19,503 (3,276) | 1,450 | PromptError | 0 | 0 |
| W · 96 KB shared | 7 | 46.202 | 27,175 (3,191) | 821 | Supported | 0.158 | 0.125 |
| D · Direct Qwen | 1 | 36.559 | 17,527 (16) | 596 | Supported | 0.115 | 0.095 |
| S · 96 KB local | 15 | 24.070 | 56,849 (51,367) | 951 | PromptError | 0 | 0 |
| P · 12 KB shared | — | — | — | — | Interrupted | — | — |

A and S each counted as one missing prediction. Neither got a substitute answer from a draft. Two independent reviewers read the entire paper and the two distinct replies without run labels or answer annotations. Both found both replies supported. One noted that the direct reply overstated how often links are implicit. The other found one inline ID absent from its array but identified other supporting passages.

Why the low F1 scores? The single reference uses a 23-word span about selecting and connecting events, with one evidence passage. W used 98 words and 15 IDs. D used 308 words and 20 IDs. Both covered more factors. F1 rewards overlap with the annotated answer and evidence. The independent reading checked whether the paper supported the responses. These are separate questions.

Local provider charges were zero. Reasoning was set to auto with effective effort none. The service reported no separate reasoning count. Cached tokens are included in input. The same service could reuse prefixes across runs. Direct Qwen took less time and used fewer total tokens than W in this observation.

## Where the failures happened

* **A, call 9.** The 12,000-byte limit scheduled eight sections and three merges. Five summaries passed. Reader six returned 1,314 bytes against a 1,152-byte limit. The remaining seven calls were needed for two readers, three merges, writing and review. No call was available for repair.
* **S, call 15.** The 96,000-byte limit also fit the paper in one section. Planning used 13 calls, including 12 reads. The reader finished. The writer wrapped its JSON in Markdown. The last call could not cover both correction and review.
* **P, call 9.** The partial capture shows eight replies and one timeout. With 560.135 seconds left overall, the controller allowed 7.713 seconds plus 1.928 extra for the next reader. At dispatch 9.640 seconds remained for this call. The service recorded a timeout after 9.640 seconds. The client reported PromptError. Seven calls remained uncommitted. A reservation in the private service directory prevented confirmation of an idle client. The listener closed and the temporary model store was removed. Preserve the reservation and stopped series. Do not retry or score it.

The private diagnostic is `series/P/capture.json` under the same directory as the walkthrough. Its SHA-256 at analysis was `f538e3e537a592d1aa95c0fea3a07b76d76b6fca96ac8e031197ced8538b3cea`. Check the last allowance, send, service and transport_error events. This file lacks the final service verification required for inclusion in the four-run reader.

## Next decisions

Keep defaults unchanged. Replay the [reader timing rule](../section-time.md) against completed and interrupted calls. Measure how often extra time fits while preserving the remaining work. A timeout gives only a lower bound on the time needed. Test planning reserves separately from changes in communication. On new questions compare actual delivery, support, overlap and time against the same model working directly. Stage 1C and formal published benchmark evaluation remain open.
