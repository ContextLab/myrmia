# Can a model find the right evidence?

**What helped most?** Two readers working separately often dropped the link between articles. [Searching across their combined results](passage.md) kept all required evidence in 49 of 64 cases, up from 6. Llama then gave 21 correct answers using three articles, compared with 22 using all ten. The shorter prompts used about 63% fewer reported tokens. On [256 new questions](passage.md#does-a-fourth-article-help), adding a fourth article recovered missing evidence on 14 questions but gave one fewer exact answer overall.

Start with [the Oz results](oz-results.md) for facts scattered across 14 novels. Try [HotpotQA](#a-harder-test-with-hotpotqa) for questions that need more than one Wikipedia article. To compare the cost of sending long passages or short excerpts to a paid model, see [the book comparison](frontier.md#can-the-same-model-do-better).

The questions below give the reader quoted phrases to look up. [Can a reader start with just the question?](discovery.md) follows a model’s own searches across the books and through a Python package.

## Find a needle in the Oz novels

A summary can omit a detail that becomes important later. Can an agent recover the fact and show you the page? We wrote a **needle-in-a-haystack test** using the 341 chapters of [L. Frank Baum’s Oz novels](editions.md). We used existing details so you can check the answer in a real book.

Fourteen questions each target one novel. Two more require answers from different novels in a specified order. For example, a hen and a traveler each describe a lucky number. The worker must return both numbers with their chapters. Quoted phrases give the search a starting point. This makes it possible to separate a failed search from a mistake reading the result.

[Compare four ways to divide the work](oz-results.md) or [compare the same models with long and short passages](frontier.md#can-the-same-model-do-better). These tests use our own questions and scoring rules. Published scores on other needle tests measure different tasks.

## Run it locally

Install [Myrmia](install.md) and start a [local model](workers.md) with at least an 8,192-token context. From the checkout root, replace `MODEL_ID` in either command. Choose a fresh output path for each run. Put both model options on one command to share the reading tree.

```sh
python -m benchmarks.needles --ollama MODEL_ID --output .benchmarks/ollama.jsonl
python -m benchmarks.needles --lm-studio MODEL_ID --output .benchmarks/studio.jsonl
```

The benchmark first creates the [reading tree](document-processing.md) with 4,298 offline Python calls. A simple reader keeps the beginning and end of each passage or group of notes, up to 400 bytes. It never sees the questions. The final digest is deliberately lossy. Only the answering stage calls the model.

| Mode | Who finds the evidence? | Who supplies the citation? |
| --- | --- | --- |
| `digest` | The model sees the digest and question alone. | Model |
| `agent` | The model may request one original-text search per quoted phrase. | Model |
| `guided` | Python searches for the exact phrases in the question. | Model |
| `attached` | Python performs the same searches and asks the model only for the answer. | Python uses the returned file and chapter when the hits agree. |

Select a subset with `--modes digest agent`. Each question starts fresh. A complete comparison uses 64 initial model calls per model, plus up to 18 lookup follow-ups. It uses temperature zero and allows 120 output tokens per call. A response that runs out of tokens counts as a failure. No retries or answer-key feedback are provided.

## Read the scores

The runner prints totals for each condition and writes one JSON record per question. Each record includes the model response, searches, passage locations, elapsed time and call count. `depth_pct` measures each search phrase’s byte position as a percentage of the concatenated chapter text. The [questions and scoring code](https://github.com/ContextLab/myrmia/blob/main/benchmarks/needles.py) are available for inspection.

- **Retrieved** requires every expected answer to occur in a returned passage from the correct chapter. A model guessing from the digest alone cannot earn this point.
- **Answer** compares the answer field with the key, ignoring case, extra whitespace and final sentence punctuation. Extra prose fails this strict check even if it includes the correct words.
- **Mentioned** counts responses that contain the expected words in the answer field, even with extra names or contradictory statements. Use this to diagnose formatting errors.
- **Citation** requires the correct book and chapter numbers in order. A guessed citation can match by chance.
- **Grounded** requires all three checks. For two-book questions, both answers and both citations must pass.

Compare the scores to find where the process broke down. A high retrieval score with low answer accuracy calls for checking how the worker reads and formats evidence. Correct answers paired with incorrect chapter numbers suggest moving citation handling into Python.

This is a small, reproducible test of phrase retrieval and evidence handling. The questions include exact search phrases. The books may be familiar to a model. The test leaves open how well the model handles paraphrases, questions without answers or longer reasoning chains. A matching passage is evidence for inspection, and the score alone cannot establish how the model reached its answer.

## A harder test with HotpotQA

What if you don’t know what phrase to search for? A question might describe a film and ask where its director was born. A reader who sees only the biography may have no reason to keep it. Dividing the reading saves space only if the final writer gets both clues.

[HotpotQA](https://hotpotqa.github.io/) supplies questions, answers and the sentences needed to support them. We used its **distractor** version, which mixes relevant and unrelated articles. The answer key lets us check whether dividing the work loses evidence even when a model guesses the right answer.

1. **Direct.** One worker sees all ten articles and gives the answer with sentence references.
2. **Two readers.** Each sees five articles and selects up to four sentences. The final writer sees only those sentences and gets the same answering instructions.

The [benchmark script](https://github.com/ContextLab/myrmia/blob/main/benchmarks/hotpot.py) compares one direct model call with a fixed Myrmia plan (`Client.submit_plan`). The script chooses the split. Both readers and the writer use the same model. See [what changed when Python selected the evidence](passage.md).

We tried both approaches on the same 64 questions from the development set. Of these, 51 connect facts across articles and 13 compare entities. **Exact answer** counts matching answers. **Both exact** also requires every supporting sentence and no extras. **F1** gives partial credit from 0 to 100. Joint F1 rewards getting the answer and evidence together.

### Results on 64 matched questions

**The readers lost important evidence.** With Qwen, the direct worker got 43 answers right and the reader plan got 29. With Llama, the reader plan gained just one correct answer while tripling the call count. If all ten articles fit, this experiment favors giving them directly to the answering worker.

Compare rows for the same model first. Llama used Ollama and Qwen used LM Studio. **Failures count.** In the Qwen reader plan, 19 reader calls hit the output limit and sent no evidence. One final answer also hit the limit. Even [excluding the 17 affected questions](#calls-timing-and-failures), direct Qwen got 30 of 47 right versus 24 with readers.

The hummingbird marks the Myrmia reader plans. Switch measures to compare answers, evidence, time and model use.

```{raw} html
<section class="experiment" hidden aria-label="HotpotQA direct answers and two-reader plans">
  <label>Compare by<select id="hotpot-metric"></select></label>
  <div class="legend" id="hotpot-legend"></div>
  <div class="bars" id="hotpot-bars"></div>
  <p id="hotpot-note" aria-live="polite"></p>
</section>
```

```{table}
:class: hotpot-results

| Model and strategy | Exact answer ↑ | Exact support ↑ | Both exact ↑ | Answer F1 ↑ | Support F1 ↑ | Joint F1 ↑ |
|---|---:|---:|---:|---:|---:|---:|
| Llama 3B direct | 17/64 | 1/64 | 1/64 | 34.98 | 20.45 | 8.86 |
| Llama 3B readers | 18/64 | 2/64 | 2/64 | 39.40 | 21.54 | 12.20 |
| Qwen 35B-A3B direct | 43/64 | 29/64 | 23/64 | 77.21 | 78.44 | 63.72 |
| Qwen 35B-A3B readers | 29/64 | 14/64 | 11/64 | 54.11 | 49.09 | 38.22 |
```

### How do published systems compare?

[The QUARK paper, Table 1](https://aclanthology.org/2020.emnlp-main.711.pdf#page=4) reports results for systems trained for this task on the same version of HotpotQA. They used all 7,405 questions in the development set. Our sample covers 64 of them. Both percentages and F1 scores use a 0–100 scale.

| System | Exact answer ↑ | Both exact ↑ | Joint F1 ↑ |
|---|---:|---:|---:|
| Published · QUARK | 67.75% | 44.35% | 72.26 |
| Published · SAE with RoBERTa | 67.70% | 46.81% | 72.75 |
| Our 64 questions · Qwen direct | 67.19% | 35.94% | 63.72 |
| Our 64 questions · Qwen with readers | 45.31% | 17.19% | 38.22 |

The direct Qwen answer rate looks close to QUARK’s. The gap widens when the sources must match too. To judge whether adding readers helped, compare the two Qwen rows. They cover the same questions and include the effects of the output limits.

The [official scorer](https://github.com/hotpotqa/hotpot/blob/master/hotpot_evaluate_v1.py) ignores case, punctuation, articles and whitespace. It can reject reasonable variants. For example, the Qwen readers retained both supporting facts for one question, but the writer answered “Finnmark” where the key said “Finnmark county.”

Looking at individual questions shows what the totals hide. Llama readers fixed seven answers and lost six (two-sided exact paired *p* = 1.0). For both answer and support together, they gained two and lost one (*p* = 1.0). Qwen readers gained one answer and lost 15 (*p* = 0.0005). They gained one joint match and lost 13 (*p* = 0.0018). These exploratory tests use only discordant pairs, without correction across metrics. A one-question gain provides little evidence of a repeatable benefit.

### What reached the answering worker?

**Qwen’s readers kept over half the facts but gave the writer every clue on just 25 of 64 questions.** The direct prompts included all 160 supporting sentences. We reconstructed which sentences reached the writer from the saved reader replies. The verified score treats references to unseen sentences as errors, even if someone guessed the right ID.

```{raw} html
<section class="experiment" hidden aria-label="What the two readers sent to the writer">
  <label>Compare by<select id="visibility-metric"></select></label>
  <div class="legend" id="visibility-legend"></div>
  <div class="bars" id="visibility-bars"></div>
  <p id="visibility-note" aria-live="polite"></p>
</section>
```

```{table}
:class: hotpot-visibility

| Readers | Facts kept ↑ | All facts kept ↑ | Nothing sent ↓ | Unseen sources cited ↓ | Verified joint F1 ↑ |
|---|---:|---:|---:|---:|---:|
| Llama | 61/160 | 6/64 | 19/64 | 36/64 | 11.57 |
| Qwen | 87/160 | 25/64 | 14/64 | 0/64 | 38.22 |
```

Of Llama’s 18 exact reader answers, 13 came from selections missing at least one labeled fact. For Qwen, that happened on 11 of 29. A correct answer can reflect another valid source, prior knowledge or a guess. The trace alone cannot tell us which. Even with all articles available, direct Llama cited nonexistent sentence IDs in 5/64 cases. Direct Qwen did so in 0/64.

### Can a cheaper worker answer first?

Could we skip Qwen when Llama cites a sentence containing its answer? Keep a short Llama answer only if every citation is valid, the citations cover at least two articles and at least one cited sentence contains the answer after normalization. Send everything else, including yes/no answers, to Qwen.

**This is a replay.** We applied the rule to saved direct answers from both models on the same 64 questions. The counts estimate what a live run would need.

```{raw} html
<section class="experiment" hidden aria-label="Replay the two-article rule">
  <label>Compare by<select id="replay-metric"></select></label>
  <div class="legend" id="replay-legend"></div>
  <div class="bars" id="replay-bars"></div>
  <p id="replay-note" aria-live="polite"></p>
</section>
```

```{table}
:class: hotpot-replay

| Strategy | Exact answer ↑ | Both exact ↑ | Calls ↓ | Qwen tokens ↓ | Total tokens ↓ |
|---|---:|---:|---:|---:|---:|
| Llama 3B | 17 | 1 | 64 | 0 | 111,761 |
| Llama then selective Qwen | 40 | 21 | 117 | 99,210 | 210,971 |
| Qwen alone | 43 | 23 | 64 | 117,875 | 117,875 |
```

The rule saved **15.8% of Qwen tokens** and increased total tokens by **79.0%**. Of the 11 answers kept, four were exact and only one had both answer and evidence correct. Finding the answer string in a cited sentence does little to verify the reasoning between articles.

Summing the recorded direct calls gives 124.7 seconds for Llama, 270.1 for Qwen and **354.6 for the two models together**, a 31.3% increase over Qwen. This estimates sequential call time with no switching penalty. It includes any loading and cache effects in those recordings.

The two-step approach gained one exact answer and lost four against Qwen. Its gap was −4.69 percentage points with an approximate paired interval of −16.47 to +7.78 using the [same interval method](methods.md#replay-the-experiment). That leaves substantial uncertainty. This is an exploratory rule on previously examined questions. After preparing the validation file below, reproduce it with `python -m benchmarks.evidence_gate .benchmarks/hotpot.jsonl`.

### Calls, timing and failures

```{table}
:class: hotpot-effort

| Model and strategy | Calls ↓ | Hit output limit ↓ | Calls reporting usage | Reported tokens ↓ | Seconds ↓ |
|---|---:|---:|---:|---:|---:|
| Llama 3B direct | 64 | 0 | 64/64 | 111,761 | 124.7 |
| Llama 3B readers | 192 | 1 | 191/192 | 134,021 | 152.9 |
| Qwen 35B-A3B direct | 64 | 0 | 64/64 | 117,875 | 270.1 |
| Qwen 35B-A3B readers | 192 | 20 | 172/192 | 121,397 | 483.6 |
```

All 512 calls count. Total tokens include only returned usage. The adapter discarded partial text and usage on calls that hit the output cap. A failed reader passed no IDs, and a failed final answer scored zero. Llama lost one final call. Qwen lost 19 reader calls and one final call across 17 questions.

As a sensitivity check, remove both sides of every pair affected by a failed call. Qwen still went from 30/47 to 24/47 exact answers and from 15/47 to 10/47 joint matches. Llama went from 17/63 to 18/63 answers and from 1/63 to 2/63 joint matches. These subsets favor easier calls. The main comparison retains every question.

### Replay and rerun

Download the {download}`Llama call records <assets/hotpot-llama3.jsonl>` or {download}`Qwen call records <assets/hotpot-qwen35.jsonl>`. The records contain question IDs, model responses, usage, errors and elapsed time. Rescoring checks the paired IDs and call roles, then rebuilds answers, citations and visibility from the responses. It requires the source dataset and runs without a model server.

Use the [validation Parquet file](https://huggingface.co/datasets/hotpotqa/hotpot_qa/tree/refs%2Fconvert%2Fparquet/distractor/validation) from the [HotpotQA dataset](https://huggingface.co/datasets/hotpotqa/hotpot_qa) (CC BY-SA 4.0). From a checkout, with `curl` and `uv` installed, run the following. The data conversion is separate from Myrmia’s runtime dependencies.

```sh
mkdir -p .benchmarks
curl -fL 'https://huggingface.co/datasets/hotpotqa/hotpot_qa/resolve/refs%2Fconvert%2Fparquet/distractor/validation/0000.parquet' -o .benchmarks/hotpot.parquet
uv run --no-project --with duckdb python - <<'PY'
import duckdb
duckdb.sql("COPY (SELECT * FROM '.benchmarks/hotpot.parquet') TO '.benchmarks/hotpot.jsonl' (FORMAT JSON)")
PY
python -m benchmarks.hotpot .benchmarks/hotpot.jsonl --rescore docs/assets/hotpot-llama3.jsonl
python -m benchmarks.hotpot .benchmarks/hotpot.jsonl --rescore docs/assets/hotpot-qwen35.jsonl
```

The recorded Parquet SHA-256 is `c20b638ca82b21d04fe12e14ff417ad05153d4d215a65de54497fca4e972f7c6`. The validation set contains 7,405 questions. The sample takes the first 64 IDs ordered by the SHA-256 of `myrmia-v1/` followed by the ID. We used the distractor split from Yang et al., [*HotpotQA: A Dataset for Diverse, Explainable Multi-hop Question Answering*](https://hotpotqa.github.io/) (EMNLP 2018). The dataset and derived records are shared under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

To repeat inference locally, load one of the models and choose the corresponding command with a fresh output path.

```sh
python -m benchmarks.hotpot .benchmarks/hotpot.jsonl --ollama llama3.2:3b --output .benchmarks/new-llama.jsonl
python -m benchmarks.hotpot .benchmarks/hotpot.jsonl --lm-studio qwen/qwen4-35b-a3b --output .benchmarks/new-qwen.jsonl
```

A run makes four calls per question, alternating which strategy goes first. It requests temperature zero and 128 generated tokens per call. Set `--count` on both inference and replay for another sample size. Check context limits and server errors before interpreting differences. The archived responses cannot verify server-side input truncation. The comparison measures a fixed two-reader plan on a small development sample. It leaves open how the automatic planner, longer output budgets or a different retrieval strategy would perform.
