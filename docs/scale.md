# Can a 3B model match a 27B model?

You have hundreds of customer reviews to sort. Can a small model handle most of them and leave the difficult cases to a larger one? We chose reviews with known positive or negative labels so we could count exactly which mistakes a second opinion fixed.

**Qwen 27B alone was the most accurate in both tests.** If you only have Llama 3B, ask it once per batch. Using Myrmia to split each batch among three Llama workers reduced accuracy in both tests and used **29% to 32% more tokens**.

**Mixing models worked better than splitting alone.** On 288 new reviews, Myrmia kept 253 labels from Llama. Qwen checked the remaining 35. Together they got **95.1%** right, compared with **92.7%** for Llama alone and **98.3%** for Qwen alone. This saved 78% of Qwen’s tokens, though the two models together used more tokens than either alone.

## The task

We used [UCI Sentiment Labelled Sentences](https://archive.ics.uci.edu/dataset/331/sentiment+labelled+sentences) from Amazon, IMDb and Yelp. Kotzias and colleagues selected sentences with clear sentiment, so these examples are easier than many support tickets. Either model may have seen them during training. The [dataset](https://doi.org/10.24432/C57604) is available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Each test used 12 batches of 24 reviews. Only the scorer saw the answer key. Missing, malformed or repeated labels counted as mistakes.

- **One model alone** means one call per batch to Llama 3.2 3B or Qwen 3.8 27B.
- **Myrmia split** gives eight reviews to each of three Llama workers. Python puts their answers back in order.
- **Myrmia with Qwen checks** compares both Llama attempts. If they disagree or either answer is missing, Qwen decides. We supplied this plan and the rule for asking Qwen.

**Reading the tables.** ↑ Higher is better for accuracy. ↓ Lower is better for time, calls and tokens at the same accuracy. Total tokens include both prompts and replies.

## First test with only small workers

Would shorter lists make it easier for Llama to keep track of the review numbers? We sent the same 288 reviews through both Llama approaches and asked Qwen to label them independently.

| Strategy | Accuracy ↑ | Correct ↑ | Calls ↓ | Total tokens ↓ | Seconds ↓ |
|---|---:|---:|---:|---:|---:|
| Llama 3B alone | 92.0% | 265/288 | 12 | 6,436 | 19.38 |
| Myrmia split · Llama 3B | 91.0% | 262/288 | 36 | 8,306 | 18.69 |
| Qwen 27B alone | **99.3%** | 286/288 | 12 | 6,931 | 103.92 |

**Splitting cost three times as many calls for three fewer correct answers.** Both Llama approaches formatted every label correctly. Shorter lists fixed nine mistakes and introduced twelve. Sending three prompts per batch used 1,870 extra input tokens across the 12 batches. Both approaches generated 864 output tokens.

The small time difference includes a cold start for Llama alone. On batches 2 through 12, Llama alone took 15.70 seconds and the split plan took 17.07. The accuracy gap was also small enough to go either way on another sample (−1.04 percentage points, approximate 95% interval −4.17 to +1.39).

(a-second-test-with-selective-escalation)=
## Can Qwen settle disagreements?

The two Llama attempts made different mistakes. Could disagreement tell us when to ask Qwen for help? We fixed the rule before opening a new set of 288 reviews. Change the measure below to see which strategy wins for accuracy, time or model use. The hummingbird marks both plans that use Myrmia.

```{raw} html
<section class="experiment" id="reviews" aria-label="Second review test">
  <label>Compare strategies by<select id="review-metric"></select></label>
  <div class="legend" id="review-legend"></div>
  <div class="bars" id="review-bars"></div>
  <p id="review-note" aria-live="polite"></p>
</section>
```

```{table}
:class: review-results

| Strategy | Correct ↑ | Qwen calls ↓ | All calls ↓ | Qwen tokens ↓ | Total tokens ↓ | Seconds ↓ |
|---|---:|---:|---:|---:|---:|---:|
| Llama 3B alone | 267/288 | 0 | 12 | 0 | 6,261 | 17.88 |
| Myrmia split · Llama 3B | 247/288 | 0 | 36 | 0 | 8,269 | 20.83 |
| Myrmia · Llama + Qwen checks | 274/288 | 11 | 59 | 1,482 | 16,012 | 60.79 |
| Qwen 27B alone | 283/288 | 12 | 12 | 6,756 | 6,756 | 103.08 |
```

**Why did mixing help?** Qwen got 34 of its 35 reviews right. It fixed seven errors without spoiling any correct answers from Llama’s first pass. But the two Llama attempts agreed on 13 wrong answers. Those reviews never reached Qwen.

**Why did the split score fall to 85.8%?** A worker repeated eight reviews alongside their labels. All eight labels were correct but failed the format check. Even counting those would leave the split at 255/288 (88.5%), below Llama alone.

**What did we save?** Qwen read 88% fewer reviews and processed 78% fewer tokens. We still needed 11 Qwen calls instead of 12 because 11 batches contained at least one disputed review. The other 48 calls went to Llama. On [individual quiz questions](frontier.md#what-if-both-models-run-locally), skipping a question saves an entire Qwen call.

**Did the team match Qwen?** It got nine fewer answers right. Before testing we chose a tolerance of five percentage points, about one extra mistake per 20 reviews. The observed gap was 3.12 points, but the plausible range extended to 5.56 points. We can’t conclude the team reliably stayed within our limit.

### How we counted cost and uncertainty

The mixed approach used 14,530 Llama tokens and 1,482 Qwen tokens (1,376 input and 106 output). With one flat rate per model, it would beat Qwen alone on price only if a Qwen token cost more than 2.76 times a Llama token. Both models ran locally. The 60.79 seconds add both Llama runs and 22.07 seconds of Qwen checks. Qwen alone includes 5.54 seconds of loading, which also warmed it up for the checks.

To estimate uncertainty, we drew 12 batches at random with replacement 10,000 times, keeping the predictions for each batch together. The approximate 95% interval for the mixed approach minus Qwen was −5.56 to −0.69 percentage points. The team gained one correct answer and lost ten relative to Qwen.

## How do other systems score on these reviews?

The [original UCI study, Table 2](https://doi.org/10.1145/2783258.2783380) reports accuracy separately for each source. Its GICF model learned to predict individual sentences from ratings of entire reviews. We grouped our second test by source to see where asking for help made a difference. It includes 88 Amazon reviews, 99 from IMDb and 101 from Yelp.

| Accuracy by source | Amazon ↑ | IMDb ↑ | Yelp ↑ |
|---|---:|---:|---:|
| Published · Logistic regression on word counts | 79.0% | 76.2% | 75.1% |
| Published · GICF | 88.2% | 86.0% | 86.3% |
| Our sample · Llama once | 94.3% | 89.9% | 94.1% |
| Our sample · Myrmia with Qwen checks | 96.6% | 92.9% | 96.0% |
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
