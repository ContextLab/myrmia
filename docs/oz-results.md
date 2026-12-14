# What changed when the worker could reopen a book?

A 3B model supplied **14 of 16 grounded answers** when Python found the passages and filled in the chapter numbers. The same model made **zero** successful searches when it had to request the passages itself. Giving a worker a tool and getting useful evidence into its context are different problems.

## Same books, same sixteen questions

Each row covers the [same tasks and scoring rules](benchmark.md) across fourteen public-domain Oz novels. A grounded answer needs the exact answer, the right citation and a passage containing the answer in that chapter. The digest has no source passages, so its grounded score is zero by construction. Use the **Answer** column to see what each model could do with the digest alone.

| Worker | Evidence and citation | Retrieved | Answer | Citation | Grounded | Two-book grounded | Model calls |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Llama 3.2 3B | Digest only | 0 | 0 | 0 | 0 | 0/2 | 16 |
| Llama 3.2 3B | Worker searches | 0 | 0 | 0 | 0 | 0/2 | 16 |
| Llama 3.2 3B | Python searches | 16 | 1 | 0 | 0 | 0/2 | 16 |
| Llama 3.2 3B | Python searches and cites | 16 | 14 | 16 | 14 | 1/2 | 16 |
| Qwen4 35B A3B | Digest only | 0 | 3 | 0 | 0 | 0/2 | 16 |
| Qwen4 35B A3B | Worker searches | 15 | 15 | 13 | 13 | 2/2 | 34 |
| Qwen4 35B A3B | Python searches | 16 | 16 | 13 | 13 | 2/2 | 16 |
| Qwen4 35B A3B | Python searches and cites | 16 | 15 | 16 | 15 | 2/2 | 16 |

**Follow one question.** Dorothy eats supper with a “rich Munchkin himself.” Searching that exact phrase reopens book 1, chapter 3. In the last strategy the worker only has to return *Boq*. Python attaches the location to produce `Boq | 1.3`. With two questions, both answers and both references have to be in order.

The wording matters. Asked to give answers **and** citations from retrieved text, Llama mentioned the expected words 15 times but passed the exact answer check only once. One response reached its 120-token limit and counts as a miss. The last strategy also simplifies the answer prompt, so the gain cannot be attributed solely to citation handling. Qwen lost one exact answer on that simpler prompt.

These questions contain unique quoted phrases. The index construction uses deterministic Python work, excluded from model call counts. The two models ran through different local servers. A one-question gap on this sample tells us little about equivalence on new problems. Compare [natural questions with distractors](benchmark.md#a-harder-test-with-hotpotqa) and [classification on fresh reviews](scale.md).

## Verify the scores

Download the {download}`128 recorded responses <assets/oz.jsonl>`. From a source checkout, replay the strict scorer without a model. It reopens each byte range in the bundled books and checks the grades against the saved results.

```sh
python -m benchmarks.rescore_oz docs/assets/oz.jsonl
```

The records use `llama3.2:3b` on Ollama and `qwen/qwen4-35b-a3b` on LM Studio. All four conditions used temperature zero with up to 120 output tokens per call. The attached condition was run separately after the other three. See [how to rerun inference](benchmark.md#run-it-locally).
