# How to check the benchmark results

The [benchmark charts](frontier.md) compare ways to answer the same questions. If a cheaper strategy gets close to the larger model, check what it actually saves. Fewer paid calls, fewer tokens and less time can lead to different choices.

The commands below let you check the scores from saved answers without paying for new calls. Run the commands from a source checkout with [Myrmia installed](install.md).

## Local and paid calls

We tested two decisions. Should a local model hand an uncertain question to a paid model? Should a reader search a book before sending it to a model? The [multiple-choice comparison](frontier.md#when-is-it-worth-paying-for-help) counts correct letters and the [book comparison](frontier.md#can-the-same-model-do-better) counts exact answers. Both use the provider’s token counts to price the calls each strategy would need.

```sh
python -m benchmarks.pilot
```

This reads the {download}`first 96 questions <assets/pilot.jsonl>`, {download}`next 96 questions <assets/repeat.jsonl>` and {download}`Oz answers <assets/haystack.jsonl>`. Each question file includes the ID, answer key, local choice, score and independent Kimi answer. We use the [datasets and licenses below](#replay-the-experiment), taking questions 257–288 and 289–320 in each sorted list. We checked for overlapping IDs and repeated question text. Public questions may appear in model training.

**Multiple choice.** We asked [Flash in Ollama](routing.md#openjev-flash) for a label and used its relative score among the available options. We chose 0.90 after seeing the first set and kept it fixed for the next set. For a missing score or one below the cutoff, use Kimi's independent answer. The test collects all answers, then adds up only the calls each strategy would use. A single correct letter earns credit. The server comparison uses Qwen4 35B A3B BF16 with one output token on the first set.

**Oz.** For each of [16 questions](benchmark.md#find-a-needle-in-the-oz-novels), we placed the passages containing the clues at varying positions among 20 excerpts of 2,600 characters each. Each quoted clue appears once. The short version uses Myrmia to search all 341 chapters for each quoted phrase and return up to two 864-byte excerpts per phrase. We keep the question and answer instructions identical. Exact answers count after normalizing case, spaces and final punctuation. Both parts of a two-book answer must match in order. The [citation test](oz-results.md) scores sources separately.

**Models and cost.** We used temperature zero and requested no thinking. Ollama used a 32,768-token window for Oz and allowed 64 output tokens. Through [Hugging Face](https://huggingface.co/docs/inference-providers/pricing), DeepInfra served Kimi K3.1 Pro with limits of 64 tokens per quiz and 128 per book question. Its reported usage includes more than the visible answer. We multiplied each input count by $1.90 and each output count by $9.50, then divided the sum by a million. Kimi took 14.46 seconds with short excerpts and 24.77 with long ones. The short version also needs about 37 seconds to index the books once, plus search time. The 224 Kimi calls used $0.426723 of credits. Rates can change. Times sum individual requests and exclude setup unless stated.

**Repeat local calls.** Prepare the [question files](#replay-the-experiment) first. These commands use local Ollama. Substitute your own local tunnel port for a server. For paid collection, `python -m benchmarks.pilot --help` lists the options. A paid run requires an explicit billing organization, `HF_TOKEN`, a fresh output path and an estimated limit. Check [current rates](https://router.huggingface.co/v1/models) first. The estimate cannot enforce a provider spending cap.

```sh
mkdir -p .benchmarks/raw
uv run --no-project --with pyarrow python -m benchmarks.pilot --collect flash --output .benchmarks/raw/flash.jsonl
uv run --no-project --with pyarrow python -m benchmarks.pilot --collect fresh --output .benchmarks/raw/fresh.jsonl
python -m benchmarks.haystack --model llama3.2:3b --output .benchmarks/raw/local.jsonl
```

To rebuild all charts, save the remaining four files in the same directory. Use `--collect server` for `server.jsonl` and `benchmarks.haystack --modes long` for `remote.jsonl`, both with Qwen4 on the forwarded port. The two paid runs use `--collect pilot` for `pilot.jsonl` and `--collect repeat` for `repeat.jsonl`. Then combine and check all seven files against the original questions.

```sh
uv run --no-project --with pyarrow python -m benchmarks.pilot --pack .benchmarks/raw --output .benchmarks/combined
```

## How the local comparison works

Can we learn when to ask for help on one kind of question and use that rule on another? We used [three public tests](frontier.md#how-do-published-models-score) so we could always keep one test separate when choosing a cutoff. We included random selection to see whether the smaller model could identify difficult questions better than chance.

We asked Llama 3.2 3B twice and Qwen 3.8 27B once on each of 768 questions. For each set of 256, we chose a cutoff using the other 512. A loss means accepting a wrong answer when Qwen was right. A win is the reverse. The limit controls losses on the 512 practice questions. Errors can be higher on new questions.

The Llama and Qwen columns count correct answers when each model works alone. The **Myrmia** column counts correct answers when its rule chooses between them. With one Llama answer and a 2% limit, we got 696/768 correct, against 551 for Llama and 708 for Qwen. Choosing the same number of questions at random for Qwen would average 641.5.

↑ Higher is better for correct answers and savings. ↓ Lower is better for calls, tokens and time at the same accuracy.

| Quiz (256 each) | Llama alone ↑ | Myrmia ↑ | Qwen alone ↑ | Sent to Qwen ↓ | Qwen tokens saved ↑ | Total token change ↓ |
|---|---:|---:|---:|---:|---:|---:|
| ARC-Challenge | 189 | 248 | 249 | 167/256 | 33.4% | +75.9% |
| OpenBookQA | 175 | 234 | 241 | 140/256 | 45.2% | +71.4% |
| CommonsenseQA | 187 | 214 | 218 | 126/256 | 50.9% | +64.5% |

**Llama first** uses the score from a single attempt. **Reorder and verify** also requires a second high-scoring answer that agrees after the choices move. **Accept agreement** skips the score check. All three use Qwen when Llama fails the check. Percentages in the strategy names are limits on lost answers during practice.

| Strategy | Correct ↑ | Qwen calls ↓ | Llama tokens ↓ | Qwen tokens ↓ | Total tokens ↓ |
|---|---:|---:|---:|---:|---:|
| Qwen alone | 708 | 768 | 0 | 61,173 | 61,173 |
| Llama alone | 551 | 0 | 69,282 | 0 | 69,282 |
| Myrmia · Accept agreement | 625 | 158 | 138,006 | 12,572 | 150,578 |
| Myrmia · Llama first, 5% | 677 | 306 | 69,282 | 25,274 | 94,556 |
| Myrmia · Llama first, 2% | 696 | 433 | 69,282 | 35,428 | 104,710 |
| Myrmia · Reorder and verify, 2% | 698 | 425 | 106,075 | 34,675 | 140,750 |
| Myrmia · Reorder and verify, 1% | 703 | 498 | 98,397 | 40,514 | 138,911 |
| Myrmia · Llama first, 0% | 705 | 675 | 69,282 | 54,404 | 123,686 |

One pass at 2% saved **42.1% of large-model tokens** while processing **71.2% more tokens overall**. At flat per-token prices, Qwen would need to cost more than 2.69 times as much as Llama to make this worthwhile. The overall totals combine three separately fitted policies. The underlying collection used 199,737 tokens, including both small-model passes and the full Qwen baseline.

We counted seven invalid first answers and five invalid reordered answers. Seven CommonsenseQA questions repeated a choice, including one with two copies of the correct text. Excluding those seven questions, one pass at 2% scored 208/249 and Qwen 212/249. No questions were removed from the main results.

For a longer task, see [the HotpotQA evidence check](benchmark.md#can-a-cheaper-worker-answer-first). On [customer reviews](routing.md#can-we-save-total-tokens-too), a trained CPU classifier plus Qwen reached 96.7% against 99.5% for Qwen, using 46.0% fewer total language model tokens.

## Does the extra work save time?

A small model can process a token more quickly than a large one. To see whether this offsets the extra calls, we timed every eighth question with each model already loaded. The time columns cover those 96 questions. Accuracy covers all 768.

On an Apple M2 Max, one Llama pass with a 2% calibration limit saved **31.9% of warm call time** despite the extra tokens. Asking for a second opinion on almost everything cost more than going straight to Qwen.

| Strategy | Accuracy on 768 ↑ | Calls timed | Model time (s) ↓ | Elapsed time (s) ↓ | Time saved ↑ |
|---|---:|---:|---:|---:|---:|
| Qwen alone | 92.2% | 96 | 77.2 | 79.2 | — |
| Llama alone | 71.7% | 96 | 6.8 | 7.6 | 90.4% |
| Myrmia · Accept agreement | 81.4% | 208 | 25.1 | 26.9 | 66.0% |
| Myrmia · Llama first, 5% | 88.2% | 136 | 38.1 | 39.7 | 49.9% |
| Myrmia · Llama first, 2% | 90.6% | 153 | 51.9 | 53.9 | 31.9% |
| Myrmia · Reorder and verify, 2% | 90.9% | 202 | 50.8 | 53.0 | 33.1% |
| Myrmia · Reorder and verify, 1% | 91.5% | 197 | 58.6 | 60.9 | 23.0% |
| Myrmia · Llama first, 0% | 91.8% | 185 | 78.4 | 81.0 | −2.3% |

**How to read the times.** We retimed every eighth question in the hash ordering, 32 per dataset. The table shows seconds for those 96 questions, with accuracy from the full 768. We timed every model separately after warmup. We then summed only calls selected by each frozen policy on those same IDs. For example, one pass at 2% includes all 96 first attempts and 57 referrals. The paired subset has a slightly different referral rate from the full set. All 288 question calls and all 96 [review calls](routing.md#can-we-save-total-tokens-too) matched their original input and output token counts.

Ollama evaluation includes prompt processing and generation. Wall time includes local request overhead. First and reordered Llama prompts ran consecutively and may share cached prefixes. A single pass per call leaves timing noise. This estimates sequential work with warm models, excluding calibration, model swapping and orchestration. Actual latency can change with batching, parallelism, cache behavior and system load. Close timings may change order in another run.

For a dedicated machine rented by the hour, multiply the measured seconds **on that machine** by the hourly price and divide by 3,600. For a local electricity estimate, measure average system watts during each run and multiply by seconds divided by 3,600,000 to get kWh. We measured neither electrical power nor floating-point operations. API billing is a separate calculation.

Replay the {download}`timing records <assets/compute.jsonl>` from a checkout with `python -m benchmarks.compute`. Durations in the file are nanoseconds. To retime both experiments, download the [questions](#replay-the-experiment) and the [UCI archive](routing.md#reproduce-the-comparison), then run the following with the original Ollama weights installed.

```sh
uv run --no-project --with pyarrow --with scikit-learn==1.10.0 python -m benchmarks.compute --output .benchmarks/new-times.jsonl --chart .benchmarks/new-timing.json
```

## Can a specialist replace the first model?

A chat model must write a valid answer letter. A specialist can score the available choices directly. Does that help it answer more questions without asking Qwen? We compared both approaches on the same 768 questions, counting the time spent on every attempt.

[OpenJev](https://huggingface.co/openjev/openjev) is a 27B decision model. This local comparison uses the Apple MLX version of [OpenJev Flash 9B](https://huggingface.co/openjev/OpenJev-Flash-9B) on the same questions. The paid comparison uses the Ollama version of Flash, so the predictions can differ.

| Strategy | Correct of 768 ↑ | Flash calls ↓ | Qwen calls ↓ | Total tokens ↓ | Seconds on 96 ↓ | Time saved ↑ |
|---|---:|---:|---:|---:|---:|---:|
| Qwen alone | 708 | 0 | 768 | 61,173 | 79.2 | — |
| Flash alone | 684 | 768 | 0 | 76,276 | 33.4 | 57.8% |
| Myrmia · Flash then Qwen, 0% | 708 | 768 | 406 | 108,179 | 76.4 | 3.5% |
| Myrmia · Flash then Qwen, 1% | 714 | 768 | 133 | 86,228 | 44.5 | 43.8% |
| Myrmia · Llama, Flash, Qwen, 1% | 708 | 582 | 170 | 140,807 | 53.6 | 32.3% |
| Myrmia · Flash then Qwen, 2% | 704 | 768 | 103 | 84,049 | 43.8 | 44.7% |
| Myrmia · Llama, Flash, Qwen, 2% | 702 | 471 | 112 | 126,052 | 40.5 | 48.9% |

**Flash with a 1% calibration limit** scored 248/256 on ARC-Challenge, 242/256 on OpenBookQA and 224/256 on CommonsenseQA. It fixed 13 Qwen mistakes and introduced seven. The six-answer lead is uncertain. The approximate paired interval for the accuracy difference spans −1.14 to +2.69 percentage points, before accounting for selection across settings.

Flash took 264.4 seconds to answer all 768 questions. The table compares the same 96 timed IDs as above. The 1% policy needed Qwen on 14 of those 96. Across all 768, the policy used 9,952 Qwen tokens and 76,276 Flash input tokens, **83.7% fewer Qwen tokens and 41.0% more tokens overall**. Timing covers model calls only. The policy uses both model types, so switching them in and out of memory can erase the savings.

The percentages beside Myrmia strategies set the maximum share of practice questions where we can give up a correct Qwen answer. We used two policies. In the first, Flash answers every question. Its highest option probability decides whether to accept that answer or call Qwen. The second tries Llama first, then Flash on uncertain inputs, then Qwen on the remainder. With two opportunities to accept a cheaper answer, each stage gets half the training loss allowance. Flash only has to cover questions that reach it. Losses at each stage use the full calibration set as denominator. Both policies refit on the other two datasets for each held-out set.

This comparison measures complete answering systems. Flash gets the question in a JSON field and the options as labeled criteria. Its helper scores **only** those options at the first token position. Ollama can emit any token, including invalid replies. The Flash helper reports zero generated tokens because it reads scores directly. All prompt tokens and the full request time count. Backends, prompt formats and quantization differ. Scores on public questions may reflect training exposure. This experiment does not measure planning, browser control or reasoning over long documents.

### What happened on fresh questions?

Trying many settings can make the best one look better than it is. We picked the 1% rule and kept it fixed for a new sample. These are the first 96 questions in the paid comparison, here answered by the MLX version of Flash and a local Qwen model. We took the next 32 questions from each dataset in the same hash order, checking for repeated IDs and question text. The thresholds were 0.7433 for ARC-Challenge, 0.7228 for OpenBookQA and 0.7569 for CommonsenseQA. All 96 questions have both predictions and timings. The two workers ran separately, with the same warm-call accounting as above.

| Strategy | Correct ↑ | Qwen calls ↓ | Qwen tokens ↓ | Total tokens ↓ | Seconds ↓ |
|---|---:|---:|---:|---:|---:|
| Qwen alone | 86/96 | 96 | 7,357 | 7,357 | 74.0 |
| Flash alone | 85/96 | 0 | 0 | 9,245 | 30.7 |
| Myrmia · Flash then Qwen | 86/96 | 19 | 1,417 | 10,662 | 44.9 |

**The routed policy matched the observed score with 39.3% less call time.** It fixed two Qwen answers and lost two. The paired interval runs from −7.96 to +7.96 percentage points, too wide to establish equivalence within five points. The extra 19 calls gained just one correct answer over Flash alone. This is a useful reason to include a specialist-only baseline.

The routed policy used 80.7% fewer Qwen tokens but 44.9% more total tokens. At flat token prices the break-even ratio is 9,245 ÷ (7,357 − 1,417), or about **1.56**. For providers with separate input and output rates, use the respective counts. A local Flash pass still consumes compute even if only Qwen is billed.

Replay the {download}`fresh predictions and times <assets/confirm.jsonl>` with `python -m benchmarks.confirm`. To collect new calls after setting up both workers below, run `uv run --no-project --with pyarrow python -m benchmarks.confirm --output .benchmarks/new-confirm`. The original models ran one at a time. Keep enough memory for both if serving them concurrently.

### Repeat the Flash experiment

Download the {download}`Flash predictions <assets/flash.jsonl>` and use `python -m benchmarks.flash` in the checkout for offline replay. The file contains question IDs, option probabilities rounded by the helper, the selected answer, input token count and wall time in nanoseconds. The [text-only MLX weights](https://huggingface.co/openjev/OpenJev-Flash-9B-MLX-4bit) are from OpenJev, licensed CC BY-NC 4.0. The weights and helper are separate from Myrmia.

For new calls on Apple silicon, use the model card's local setup with the model directory named `OpenJev-Flash-9B-MLX-4bit`. Use the Flash calibration, one permutation, targeted scores, Python representation for instructions and no prefix cache. Keep the helper on loopback. We used weight revision `33cbf3727276b3fc99a08104c33b22bf1c5f05dd`, [helper revision](https://huggingface.co/openjev/OpenJev-Flash-9B/tree/b77b0fff67c77a76c16d4da50a66d2fdbc124fae/helper) `b77b0fff67c77a76c16d4da50a66d2fdbc124fae`, Python 3.12, MLX 0.32.5, mlx-lm 0.31.3 and Transformers 5.27.1. With the [question files](#replay-the-experiment) in place, run the following in a second terminal. Use `--timings .benchmarks/new-times.jsonl` with your own Ollama measurements to compare times on the same hardware. The default uses the published M2 Max timings.

```sh
uv run --no-project --with pyarrow python -m benchmarks.flash --port 3000 --output .benchmarks/new-flash.jsonl
```

## How the policy learns

1. Ask Llama 3.2 3B for the letter of the best answer. Save the probability of that token. For **Reorder and verify**, if the first answer clears the cutoff, move the first option to the end and ask Llama again. Otherwise send the question straight to Qwen. Map the new letter back to the original choice. Keep the lower score if both answers agree. A disagreement, an invalid answer or missing confidence requires Qwen.
2. On two benchmarks, ask Qwen 3.8 27B the original question independently. Use the answer key to identify losses. Starting with the highest confidence groups, keep as many Llama answers as possible within the chosen fraction of losses across **all** calibration examples. Do not count wins against losses. Never split tied scores.
3. Freeze that cutoff. Evaluate on the third benchmark using only Llama's responses to decide whether to request Qwen's answer. Repeat with each benchmark held out. The threshold is learned from 512 questions each time, and each evaluation contains 256 different questions.

The [Python API](api.rst) exposes the same policy. For example, start from a source checkout after downloading the [model records](#replay-the-experiment). This example fits on two tasks and previews one routing decision without a model server.

```python
import json
from pathlib import Path
from benchmarks.frontier import calibrate, confidence

rows = list(map(json.loads, Path("docs/assets/frontier.jsonl").read_text().splitlines()))
policy = calibrate(rows, "arc", "single", 0.02)
item = next(row for row in rows if row["dataset"] == "arc")
choice = policy.resolve(
    item["small"]["text"], confidence(item, "single"),
    fallback=lambda: item["large"]["text"],
)
print(choice)
```

For live use, pass a function that calls your stronger worker. Myrmia calls it only when needed. The caller owns its budget and cloud permissions. Refit for a different task, scoring method or model pair. This example uses token probabilities on a fixed choice set. Unrestricted generation needs a different quality signal, such as independent execution checks.

## Replay the experiment

The {download}`paired model records <assets/frontier.jsonl>` include question IDs, answer positions, scores and per-call token counts. The {download}`policy results <assets/frontier.json>` include the cutoffs and counts for each chart point. The three entries in each worker's usage array are calls, input tokens and output tokens.

From a checkout, use the following command to download and verify the original source files, validate the keys and regenerate the comparison. There is no inference during replay.

```sh
uv run --no-project --with pyarrow python -m benchmarks.frontier .benchmarks/frontier --download --report .benchmarks/replay.json
```

To generate new recordings, install the [local Ollama weights](scale.md#repeat-with-local-models). Use a fresh directory for each experiment. Rerun the same command after an interruption to resume at the next complete question.

```sh
uv run --no-project --with pyarrow python -m benchmarks.frontier .benchmarks/repeat --download --collect --records .benchmarks/repeat.jsonl
```

The sample takes the first 256 IDs sorted by SHA-256 of `myrmia-route-v1/` plus the ID in each split. We used [ARC-Challenge test](https://huggingface.co/datasets/allenai/ai2_arc) from Clark and colleagues, [OpenBookQA main test](https://huggingface.co/datasets/allenai/openbookqa) from Mihaylov and colleagues and [CommonsenseQA validation](https://huggingface.co/datasets/tau/commonsense_qa) from Talmor and colleagues. The ARC-derived records use the [CC BY-SA 4.0 license](https://creativecommons.org/licenses/by-sa/4.0/). The CommonsenseQA card lists MIT. OpenBookQA uses only the question and choices, without a supplied fact. The downloads omit question and option text. The public sets may have appeared in model training.

Each question uses an independent Ollama chat call with a 2,048-token context, temperature zero, seed 42 and thinking disabled. We deliberately stop after one token. Only a single valid option letter earns credit. We use the published answer position even when choices repeat. Order changes can expose unstable answers but do not make the two calls statistically independent.

The experiment records all three calls on every question. Policy costs count only calls the policy uses on the held-out questions, excluding training. A referral reuses the corresponding independent Qwen response, with no small-model hint. Tokenizers differ. Counts measure reported usage, without weighting for compute or cache speed. The random comparison is the expected accuracy of referring the same number of questions uniformly at random.

Intervals subtract simultaneous 97.5% Wilson bounds for the paired win and loss probabilities, giving conservative approximate 95% bounds for a fixed policy. They allow uncertainty even when observed losses are zero. They exclude variation from fitting a new cutoff and have no adjustment for browsing many policies. Treat slider comparisons as exploratory.
