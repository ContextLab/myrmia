# Can a 3B model match a 27B model?

Suppose you have thousands of customer reviews to sort. A small model can label them quickly, but every missed complaint could hide a problem. Can it catch more mistakes by handling fewer reviews at once? If that fails, can two attempts tell us which reviews need a larger model?

We ran two tests. Each uses 288 different reviews. The first changes **batch size**. The second lets a larger model **settle disagreements**. In both, compare each strategy with asking the same small model once and with asking the large model every time.

## The task

Imagine routing customer feedback into positive and negative queues. Each review needs exactly one label. We used [UCI Sentiment Labelled Sentences](https://archive.ics.uci.edu/dataset/331/sentiment+labelled+sentences), collected by Kotzias and colleagues for *From Group to Individual Labels Using Deep Features* (KDD 2015). The [dataset](https://doi.org/10.24432/C57604) is available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The authors selected examples with clear sentiment from Amazon, IMDb and Yelp. These sentences are easier than many real support tickets, and either model may have encountered them during training.

We asked Llama 3.2 3B and Qwen 3.8 27B to label each sentence positive or negative. The direct approach sends 24 reviews at once. Myrmia divides the same 24 among three Llama workers. Each labels eight, then Python puts the labels back in order. Only the scorer sees the answer key. A missing, malformed or repeated prediction counts as a mistake.

Before scoring we set a practical tolerance of five percentage points, roughly one extra mistake per 20 reviews. We considered the smaller system close enough only if the lower bound of its paired 95% interval cleared −5 points against Qwen. We resample 12 whole batches with replacement 10,000 times, keeping each method’s predictions together. With so few batches the percentile intervals are approximate. A different application may call for a tighter tolerance.

## First test with only small workers

If Llama loses track of review numbers in a long list, giving it shorter lists should help. Splitting requires three calls instead of one, so look for a gain over direct Llama large enough to justify the extra work.

| Method | Correct | Accuracy | Model calls | Input tokens | Output tokens | Seconds |
|---|---:|---:|---:|---:|---:|---:|
| Qwen 27B direct | 286/288 | 99.3% | 12 | 5,887 | 1,044 | 103.92 |
| Llama 3B direct | 265/288 | 92.0% | 12 | 5,572 | 864 | 19.38 |
| Llama 3B with Myrmia | 262/288 | 91.0% | 36 | 7,442 | 864 | 18.69 |

The split plan trailed Qwen by **8.33 points** (95% interval −11.46 to −5.21). Compared with direct Llama, it fixed nine mistakes and introduced twelve, a difference of −1.04 points (−4.17 to +1.39). All predictions had valid formatting. For example, the split plan fixed the sentiment of movie review `imdb/643` but missed a positive comment about battery life in `amazon_cells/587`.

The split plan used 29% more tokens than direct Llama. Both direct runs include a cold start. Comparing only batches 2 through 12, direct Llama took 15.70 seconds and the split plan took 17.07 seconds. The small raw timing difference in the table does not establish a speedup from splitting.

## A second test with selective escalation

The first test raised a different possibility. The two ways of asking Llama made different mistakes. Could disagreement warn us when to ask Qwen for help?

We set the rule before looking at the next 288 reviews. Keep matching labels. Send disputed or missing labels to Qwen with the original instructions. Separately, ask Qwen about every review so we know what we give up by checking only some.

| Method | Correct | Accuracy | Model calls | Input tokens | Output tokens | Seconds |
|---|---:|---:|---:|---:|---:|---:|
| Qwen 27B direct | 283/288 | 98.3% | 12 | 5,712 | 1,044 | 103.08 |
| Llama 3B direct | 267/288 | 92.7% | 12 | 5,397 | 864 | 17.88 |
| Llama 3B with Myrmia | 247/288 | 85.8% | 36 | 7,268 | 1,001 | 20.83 |
| Both Llama methods plus selected Qwen calls | 274/288 | 95.1% | 59 | 14,041 | 1,971 | 60.79 |

**Where it helped.** Checking 35 of the 288 reviews raised Llama’s accuracy from 92.7% to **95.1%**. Qwen alone scored 98.3%. Checking disagreements fixed seven Llama mistakes and introduced none. Eight reviews went to Qwen because a worker repeated their text alongside the labels, which broke the requested format.

**How much did formatting matter?** All eight echoed lines ended in the right label. Accepting those answers after the fact would raise the split plan from 247 to 255 correct (88.5%). We kept the original rule for both scoring and routing.

**Where it failed.** The two Llama methods agreed on 253 reviews and shared 13 mistakes. Qwen made one mistake on the 35 referrals. Comparing the hybrid against full Qwen, the hybrid gained one correct answer and lost ten, a difference of −3.12 points (−5.56 to −0.69). The lower bound crosses our −5 point limit. Running the same model twice with different batch sizes can leave both calls confidently wrong.

**What it cost.** Referrals used 1,376 Qwen input and 106 output tokens, down from 6,756 combined for full Qwen. Adding both Llama runs brings the hybrid total to 16,012 tokens. At a single price per token for each model, the break-even price ratio would be about 2.76 Qwen to one Llama (14,530 divided by 5,274). Actual input and output prices can differ. The hybrid time sums both Llama runs and 22.07 seconds of referrals. Full Qwen includes 5.54 seconds of model loading and warmed the model for referrals. A standalone hybrid run could take longer.

## How do other systems score on these reviews?

The [original UCI study, Table 2](https://doi.org/10.1145/2783258.2783380) reports accuracy separately for each source. Its GICF model learned to predict individual sentences from ratings of entire reviews. We grouped our second test by source to see where asking for help made a difference. It includes 88 Amazon reviews, 99 from IMDb and 101 from Yelp.

| System | Amazon | IMDb | Yelp |
|---|---:|---:|---:|
| Published · Logistic regression on word counts | 79.0% | 76.2% | 75.1% |
| Published · GICF | 88.2% | 86.0% | 86.3% |
| Our sample · Llama once | 94.3% | 89.9% | 94.1% |
| Our sample · Llama with Qwen checks | 96.6% | 92.9% | 96.0% |
| Our sample · Qwen alone | 97.7% | 97.0% | 100% |

Checking disagreements helped on all three sources. The largest gain was three extra correct movie reviews. The published tests used 1,000 sentences per source. Our smaller groups and different training conditions make these rough points of reference. For another strategy, see [how checking low scores worked on 576 more reviews](routing.md#which-answers-need-a-second-opinion).

## Replay the evidence

The {download}`first sample <assets/scale.jsonl>` and {download}`held-out sample <assets/escalation.jsonl>` contain ordered review IDs, model responses, token counts, stop reasons and timings. In the second file each large-model row includes a separate `escalation` field with zero-based positions and the extra model response. An empty selection has no extra call. One response echoed source text. We replaced the repeated reviews with `[review omitted]`, preserved its original SHA-256 digest and verified that scoring and routing stayed identical.

From a source checkout, download the dataset once. Both rescoring commands then run offline.

```bash
mkdir -p .benchmarks
curl -fL 'https://archive.ics.uci.edu/static/public/331/sentiment+labelled+sentences.zip' -o .benchmarks/reviews.zip
python -m benchmarks.scale .benchmarks/reviews.zip --rescore docs/assets/scale.jsonl
python -m benchmarks.scale .benchmarks/reviews.zip --held-out --rescore docs/assets/escalation.jsonl
```

The benchmark verifies the archive digest and sorts all 3,000 rows by SHA-256 of `scale-v1/<domain>/<line>`, with one-based line numbers. The first 288 rows form the first test. The next 288 distinct sentences, excluding repeats from the first sample, form the second. The scorer checks exact IDs, order and call counts, reconstructs routing and reports the number correct for each review source and the differences between strategies. Its final lines show batch number, key, Qwen, direct Llama, split Llama, optional hybrid and the corresponding correct counts.

## Repeat with local models

Start Ollama with the specified weights already installed. The script checks model digests and unloads only models that were absent from memory at startup. Use fresh paths for each run.

```bash
python -m benchmarks.scale .benchmarks/reviews.zip --output .benchmarks/new-scale.jsonl
python -m benchmarks.scale .benchmarks/reviews.zip --held-out --output .benchmarks/new-escalation.jsonl
```

The recorded run used an Apple M2 Max, Ollama 0.40.21, `llama3.2:3b` (`a80c4f17acd5`) and `qwen3.8:27b` (`22130167c4c2`). Each call used temperature zero, seed 42, a 4,096-token context, a 192-token output cap and thinking disabled. We grouped runs by model and alternated the two Llama methods by batch. Timings include scheduling, model loading and other machine activity. Token counts come from Ollama and depend on the tokenizer. No paid API was involved.

This tests a deliberately simple task tree and a routing policy implemented in the benchmark. A short Python loop can also split these reviews. This comparison cannot isolate the value of the scheduler or establish results for automatic planning, code generation or document reasoning. See the [other benchmarks](benchmark.md) for tasks where workers must combine evidence.
