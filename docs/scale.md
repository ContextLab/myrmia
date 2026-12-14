# Can a 3B model match a 27B model?

**How often does Llama need help?** On 288 customer reviews, Llama got 92.7% right. Asking Qwen to check 12% of the reviews raised that to 95.1%. Qwen alone got 98.3% right. The two models together used 78% fewer Qwen tokens but more than twice as many tokens overall.

On [576 different reviews](routing.md#which-answers-need-a-second-opinion), asking Qwen about a third of them brought the two models closer together.

## The task

Imagine routing customer feedback into positive and negative queues. Each review needs exactly one label. We used [UCI Sentiment Labelled Sentences](https://archive.ics.uci.edu/dataset/331/sentiment+labelled+sentences), collected by Kotzias and colleagues for *From Group to Individual Labels Using Deep Features* (KDD 2015). The [dataset](https://doi.org/10.24432/C57604) is available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The authors selected examples with clear sentiment from Amazon, IMDb and Yelp. These sentences are easier than many real support tickets, and either model may have encountered them during training.

Every method gets the same reviews in the same order and the same instruction to label each one `P` or `N`. Direct calls receive 24 reviews. The Myrmia plan uses `Client.submit_plan` to assign contiguous groups of eight to three Llama workers, then a Python worker puts their responses back in order. Only the scorer sees the answer key. A correct label earns one point. A missing, malformed or duplicated prediction earns zero. The scorer matches by review number within each call.

Before scoring we set a practical tolerance of five percentage points, roughly one extra mistake per 20 reviews. We considered the smaller system close enough only if the lower bound of its paired 95% interval cleared −5 points against Qwen. We resample 12 whole batches with replacement 10,000 times, keeping each method’s predictions together. With so few batches the percentile intervals are approximate. A different application may call for a tighter tolerance.

## First test with only small workers

| Method | Correct | Accuracy | Model calls | Input tokens | Output tokens | Seconds |
|---|---:|---:|---:|---:|---:|---:|
| Qwen 27B direct | 286/288 | 99.3% | 12 | 5,887 | 1,044 | 103.92 |
| Llama 3B direct | 265/288 | 92.0% | 12 | 5,572 | 864 | 19.38 |
| Llama 3B with Myrmia | 262/288 | 91.0% | 36 | 7,442 | 864 | 18.69 |

The split plan trailed Qwen by **8.33 points** (95% interval −11.46 to −5.21). Compared with direct Llama, it fixed nine mistakes and introduced twelve, a difference of −1.04 points (−4.17 to +1.39). All predictions had valid formatting. For example, the split plan fixed the sentiment of movie review `imdb/643` but missed a positive comment about battery life in `amazon_cells/587`.

The split plan used 29% more tokens than direct Llama. Both direct runs include a cold start. Comparing only batches 2 through 12, direct Llama took 15.70 seconds and the split plan took 17.07 seconds. The small raw timing difference in the table does not establish a speedup from splitting.

## A second test with selective escalation

We chose the routing rule after seeing the first results, then froze it before the next sample. Run both Llama methods and accept their shared label when they agree. Send disagreements and missing labels to Qwen in a separate call per affected batch. Qwen sees only the disputed reviews and the original labeling instructions. A separate direct Qwen run labels **all** 288 fresh reviews for comparison. The hybrid never reads those baseline labels.

| Method | Correct | Accuracy | Model calls | Input tokens | Output tokens | Seconds |
|---|---:|---:|---:|---:|---:|---:|
| Qwen 27B direct | 283/288 | 98.3% | 12 | 5,712 | 1,044 | 103.08 |
| Llama 3B direct | 267/288 | 92.7% | 12 | 5,397 | 864 | 17.88 |
| Llama 3B with Myrmia | 247/288 | 85.8% | 36 | 7,268 | 1,001 | 20.83 |
| Both Llama methods plus selected Qwen calls | 274/288 | 95.1% | 59 | 14,041 | 1,971 | 60.79 |

**Where it helped.** Qwen labeled 35 disputed reviews in 11 extra calls. The hybrid corrected seven direct Llama errors and introduced none, improving accuracy by 2.43 points (95% interval +0.69 to +4.17). One split worker echoed eight reviews along with their labels. The strict parser rejected those eight lines, and the hybrid escalated all eight.

**How much did formatting matter?** All eight echoed lines ended in the right label. Accepting those answers after the fact would raise the split plan from 247 to 255 correct (88.5%). We kept the original rule for both scoring and routing.

**Where it failed.** The two Llama methods agreed on 253 reviews and shared 13 mistakes. Qwen made one mistake on the 35 referrals. Comparing the hybrid against full Qwen, the hybrid gained one correct answer and lost ten, a difference of −3.12 points (−5.56 to −0.69). The lower bound crosses our −5 point limit. Running the same model twice with different batch sizes can leave both calls confidently wrong.

**What it cost.** Referrals used 1,376 Qwen input and 106 output tokens, down from 6,756 combined for full Qwen. Adding both Llama runs brings the hybrid total to 16,012 tokens. At a single price per token for each model, the break-even price ratio would be about 2.76 Qwen to one Llama (14,530 divided by 5,274). Actual input and output prices can differ. The hybrid time sums both Llama runs and 22.07 seconds of referrals. Full Qwen includes 5.54 seconds of model loading and warmed the model for referrals. A standalone hybrid run could take longer.

## Replay the evidence

The {download}`first sample <assets/scale.jsonl>` and {download}`held-out sample <assets/escalation.jsonl>` contain ordered review IDs, model responses, token counts, stop reasons and timings. In the second file each large-model row includes a separate `escalation` field with zero-based positions and the extra model response. An empty selection has no extra call. One response echoed source text. We replaced the repeated reviews with `[review omitted]`, preserved its original SHA-256 digest and verified that scoring and routing stayed identical.

From a source checkout, download the dataset once. Both rescoring commands then run offline.

```bash
mkdir -p .benchmarks
curl -fL 'https://archive.ics.uci.edu/static/public/331/sentiment+labelled+sentences.zip' -o .benchmarks/reviews.zip
python -m benchmarks.scale .benchmarks/reviews.zip --rescore docs/assets/scale.jsonl
python -m benchmarks.scale .benchmarks/reviews.zip --held-out --rescore docs/assets/escalation.jsonl
```

The benchmark verifies the archive digest and sorts all 3,000 rows by SHA-256 of `scale-v1/<domain>/<line>`, with one-based line numbers. The first 288 rows form the first test. The next 288 distinct sentences, excluding repeats from the first sample, form the second. The scorer checks exact IDs, order and call counts, reconstructs routing and reports paired differences. Its final lines show batch number, key, Qwen, direct Llama, split Llama, optional hybrid and the corresponding correct counts.

## Repeat with local models

Start Ollama with the specified weights already installed. The script checks model digests and unloads only models that were absent from memory at startup. Use fresh paths for each run.

```bash
python -m benchmarks.scale .benchmarks/reviews.zip --output .benchmarks/new-scale.jsonl
python -m benchmarks.scale .benchmarks/reviews.zip --held-out --output .benchmarks/new-escalation.jsonl
```

The recorded run used an Apple M2 Max, Ollama 0.40.21, `llama3.2:3b` (`a80c4f17acd5`) and `qwen3.8:27b` (`22130167c4c2`). Each call used temperature zero, seed 42, a 4,096-token context, a 192-token output cap and thinking disabled. We grouped runs by model and alternated the two Llama methods by batch. Timings include scheduling, model loading and other machine activity. Token counts come from Ollama and depend on the tokenizer. No paid API was involved.

This tests a deliberately simple task tree and a routing policy implemented in the benchmark. A short Python loop can also split these reviews. This comparison cannot isolate the value of the scheduler or establish results for automatic planning, code generation or document reasoning. See the [other benchmarks](benchmark.md) for tasks where workers must combine evidence.
