# What changed when the worker could reopen a book?

A summary might tell you that Dorothy had supper with a Munchkin and omit his name. If you need to check a quote, you also need to know where it came from. Should you ask the model to find the page, read it and write a citation, or let Python do some of those jobs?

We wrote [16 questions](benchmark.md#find-a-needle-in-the-oz-novels) about details in 14 public-domain novels. Each includes a phrase that points to the answer. Fourteen ask about one book each. The other two require answers from two different books. We chose these questions because we can verify both the words and their locations.

## Same books, same sixteen questions

We deliberately made the summary small enough to lose details. Python keeps just the first and last 195 bytes of each long passage and repeats that step when combining notes. Both models start with the same summary. We varied who looks up the missing details and who writes the citation.

1. **Digest only.** Answer without opening a book. A correct answer could come from the summary, prior knowledge or a guess.
2. **Worker searches.** Let the model request the original passage and cite it.
3. **Python searches.** Look up the quoted phrase automatically. The model still writes the answer and citation.
4. **Python searches and cites.** Give the model the matching text and ask only for the answer. Attach the book and chapter from the search result.

Read **Answer** to see whether the words were right. **Grounded** also requires a correct citation and a matching source passage. A summary alone can never earn that point. The [long-prompt comparison](frontier.md#can-the-same-model-do-better) uses these same questions with different instructions and scores only the answers.

↑ Higher is better for the number of questions that pass each check. ↓ Fewer model calls are better at the same accuracy.

| Worker | Evidence and citation | Retrieved ↑ | Answer ↑ | Citation ↑ | Grounded ↑ | Two-book grounded ↑ | Model calls ↓ |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Llama 3.2 3B | Digest only | 0 | 0 | 0 | 0 | 0/2 | 16 |
| Llama 3.2 3B | Worker searches | 0 | 0 | 0 | 0 | 0/2 | 16 |
| Llama 3.2 3B | Python searches | 16 | 1 | 0 | 0 | 0/2 | 16 |
| Llama 3.2 3B | Python searches and cites | 16 | 14 | 16 | 14 | 1/2 | 16 |
| Qwen4 35B A3B | Digest only | 0 | 3 | 0 | 0 | 0/2 | 16 |
| Qwen4 35B A3B | Worker searches | 15 | 15 | 13 | 13 | 2/2 | 34 |
| Qwen4 35B A3B | Python searches | 16 | 16 | 13 | 13 | 2/2 | 16 |
| Qwen4 35B A3B | Python searches and cites | 16 | 15 | 16 | 15 | 2/2 | 16 |

**Where did the smaller model struggle?** Llama made no successful searches on its own. With Python finding and citing passages it got 14 fully supported answers, compared with Qwen’s 15. For example, searching for “rich Munchkin himself” reopens book 1, chapter 3. Llama only needs to return *Boq*. Python supplies the location, giving `Boq | 1.3`.

The wording matters. Asked to give answers **and** citations from retrieved text, Llama mentioned the expected words 15 times but passed the exact answer check only once. One response reached its 120-token limit and counts as a miss. The last strategy also simplifies the answer prompt, so the gain cannot be attributed solely to citation handling. Qwen lost one exact answer on that simpler prompt.

These questions contain unique quoted phrases. The index construction uses deterministic Python work, excluded from model call counts. The two models ran through different local servers. A one-question gap on this sample tells us little about equivalence on new problems. Compare [natural questions with distractors](benchmark.md#a-harder-test-with-hotpotqa) and [classification on fresh reviews](scale.md).

## Verify the scores

Download the {download}`128 recorded responses <assets/oz.jsonl>`. From a source checkout, replay the strict scorer without a model. It reopens each byte range in the bundled books and checks the grades against the saved results.

```sh
python -m benchmarks.rescore_oz docs/assets/oz.jsonl
```

The records use `llama3.2:3b` on Ollama and `qwen/qwen4-35b-a3b` on LM Studio. All four conditions used temperature zero with up to 120 output tokens per call. The attached condition was run separately after the other three. See [how to rerun inference](benchmark.md#run-it-locally).
