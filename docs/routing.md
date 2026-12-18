# When should a model ask for help?

A support team might send a question about a missing card to a delivery specialist. The specialist might ask a colleague to double-check an uncertain answer. Myrmia lets you make both choices. A **router** picks a worker before the job starts. A **score cutoff** tells you which answers to keep.

## OpenJev Flash

For short text requests, Myrmia can ask a small local model whether one writer can handle the job. If Flash chooses one writer with a score of at least 0.90, `ask()` skips the planning call. The writer still gets a review. Otherwise the usual planner decides. A high score means Flash favors that choice. It doesn't tell you the chance that the work will pass review.

**First use.** Start Ollama on this computer at port 11434. The explicit `myrmia openjev install` command or first standalone choice call downloads [OpenJev Flash 9B](https://huggingface.co/openjev/OpenJev-Flash-9B-GGUF) (5.6 GB), verifies the file and imports it into Ollama. The weights have a separate [noncommercial license](https://creativecommons.org/licenses/by-nc/4.0/). To skip the download and all Flash calls, run `export MYRMIA_OPENJEV=off` before starting Myrmia.

- On macOS or Linux, allow about 14 GiB of free disk space for installation and 10 GiB of available RAM or 8 GiB free on one NVIDIA GPU. If setup or scoring fails, the planner can still run.
- `myrmia openjev status` checks without downloading. **Available** means you can install it. **Ready** means the model is present and passes the capacity check. Use `myrmia openjev install` to prepare it in advance.
- Automatic advice in `ask()` requires a local worker on the default LM Studio or Ollama address, planning enabled, no custom router, no files, text output and room for at least four calls. Each Flash request counts as one. The board shows its decision in Activity. A local draft on the board can also suggest one writer. You can edit the draft before starting.

To make your own choice between fixed options, use Python. If Flash can't score the options, you get `("", None)`.

```python
from myrmia import openjev_choice

label, score = openjev_choice(
    "My new card has not arrived. How can I track it?",
    {"delivery": "Track a shipment", "activation": "Activate a card"},
)
print(label, score)
```

For this example, look for `delivery`. See [Flash and Kimi on the same questions](frontier.md). That experiment tests multiple-choice answers. It doesn't measure the quality of planning decisions. Flash never authorizes a paid call.

## Train a local router

Where should a bank send a message about a new card? “It hasn’t arrived” needs a delivery check. “I can’t use it” might need activation. A wrong assignment adds a delay even when the eventual answer is correct.

The [BANKING77 dataset](https://huggingface.co/datasets/PolyAI/banking77) labels each request with one of 77 destinations. We tested whether a small program running on a CPU could recognize which requests it should handle and which to leave for a person or a model. We measured **correct destinations** and **how many requests still need help**. The test ends before anyone writes a reply.

From a source checkout, train a classifier and evaluate it on the official test split. This uses the CPU and requires no model account.

```sh
python -m pip install '.[routing]'
mkdir -p .benchmarks
base=https://raw.githubusercontent.com/PolyAI-LDN/task-specific-datasets/master/banking_data
curl -fsSL "$base/train.csv" -o .benchmarks/banking-train.csv
curl -fsSL "$base/test.csv" -o .benchmarks/banking-test.csv
python -m benchmarks.intents .benchmarks/banking-train.csv .benchmarks/banking-test.csv
```

We trained the program on 7,961 messages. It looks for words and groups of characters associated with each destination. We used another 2,042 messages to decide how far the best match must lead the runner-up. We chose the smallest lead that kept errors among accepted requests at or below 5%, then tried it on 3,080 test messages.

↑ Higher is better for accuracy. ↓ Lower is better for the work left to do at the same accuracy.

| Policy | Assigned | Accuracy on assigned ↑ | Deferred ↓ |
|---|---:|---:|---:|
| Always take the first choice | 3,080 | 2,791 (90.6%) | 0 |
| Accept a gap of at least 0.3172 (rounded) | 2,727 | 2,618 (96.0%) | 353 |

**How does that compare?** On this same test set, [Casanueva et al., Table 3](https://aclanthology.org/2020.nlp4convai-1.5.pdf#page=4) report **93.66%** for BERT-Large trained on the full training set. Our CPU model scored **90.6%** when it also had to answer every request. The **96.0%** figure covers only the requests it kept. The other 353 still need a decision.

Of the 353 requests sent for review, the classifier had **180 wrong and 173 right**. You can check the arithmetic by subtracting the 2,618 correct answers it kept from all 2,791 correct answers. Whether the extra check pays off depends on who takes those requests and how often they fix the mistakes. Removing six test messages also present in training gave 2,612 correct out of 2,721 accepted. We used scikit-learn 1.10.0 and the [original CSVs](https://github.com/PolyAI-LDN/task-specific-datasets/tree/master/banking_data) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).

## Use the router with a live worker

With the training file above, [serve the two named models in Ollama](workers.md) or substitute your own installed names. This example maps just one intent to a specialist. Every other request goes to the general worker.

```python
from pathlib import Path
from benchmarks.intents import calibrate, read
from myrmia import Client, Route, Router

model, gate = calibrate(read(Path(".benchmarks/banking-train.csv"), "train"))
prompt = "My new card has not arrived in the mail. How can I track its delivery?"
with Client() as client:
    cards = client.add_worker("llama3.2:3b")
    general = client.add_worker("qwen3.8:27b")
    router = Router(
        model,
        {"card_arrival": Route(cards, plan=False)},
        fallback=Route(general),
        gate=gate,
    )
    print(router.decide(prompt))
    print(client.ask(
        prompt, router=router, max_calls=5,
        check="Offer general ways to check card delivery without claiming "
              "access to the account or requesting private credentials.",
    ))
```

Look for `card_arrival` and `reason='accepted'`. Open the root task on the board to inspect the score, selected worker and planning permission. A worker with `plan=False` still has to pass review. A route with planning enabled lets the usual planner decide whether to split within budget. Passing `plan=False` to `ask` overrides that permission. Long documents still use the document harness.

For your own workload, call `IntentClassifier.fit` with pairs of prompts and known route labels. Fit `ConfidenceGate.fit` on separate pairs of scores and correctness flags. Keep a third set for testing. To train a choice between one author and a team, run both approaches on matched briefs and label each with the cheapest approach that passed the same independent checks. Keep variants of the same project together. An intent label alone cannot tell you whether delegation improves the answer.

A custom scorer can return a pair of label and score, including from a [Jev-style choice](https://www.jev-llm.com/use-cases/category/llm-routing/). The router accepts only configured labels and sends unknown labels, missing scores and scores below the cutoff to the fallback. It stops on callback errors. The scorer receives the prompt without attachments. It runs before the worker, outside Myrmia's call budget and cloud checks. Only use trusted code and keep the scorer local for private prompts. Remote workers still require `allow_cloud=True`. Use either `router=` or `worker=` for a request.

For an example with a live decision model, see [OpenJev Flash as a first or second worker](methods.md#can-a-specialist-replace-the-first-model). It returns a score for each allowed answer.

## Which answers need a second opinion?

Two attempts can agree on the same wrong answer. Could the score Llama gives its own label catch mistakes that agreement misses? We used [UCI customer reviews](scale.md#the-task) because every sentence has a known positive or negative label. That lets us check whether extra calls to Qwen actually fix errors.

One strategy asks Llama twice and sends disagreements to Qwen. The other asks once and sends low scores to Qwen. Both must label all 576 test reviews. Compare them with each other and with asking Qwen about every review. The [original study](scale.md#how-do-other-systems-score-on-these-reviews) gives context by source.

We chose a score cutoff of 0.97186 on 576 practice reviews. That kept 382 answers with seven errors, just under 2%. Then we tested on 576 different reviews in 24 batches. Each method got its own Qwen calls. Missing or unclear scores went to Qwen.

| Strategy | Correct out of 576 ↑ | Sent to Qwen ↓ | Calls ↓ | Qwen tokens ↓ | Total tokens ↓ |
|---|---:|---:|---:|---:|---:|
| Llama 3B | 521 (90.5%) | 0 | 24 | 0 | 12,615 |
| Two Llama passes and disagreement | 553 (96.0%) | 63 | 117 | 2,595 | 31,539 |
| One Llama pass and confidence cutoff | 562 (97.6%) | 193 | 48 | 5,568 | 18,183 |
| Qwen 27B | 573 (99.5%) | 576 | 24 | 13,495 | 13,495 |

**Why did one pass do better?** It sent three times as many reviews to Qwen. With the same number of checks per batch as the two-pass method, sending the lowest scores to Qwen got 549/576. That comparison still needs two passes to count disagreements.

**What did it cost?** Checking low scores used 59% fewer Qwen tokens and 35% more total tokens than asking Qwen every time. It finished 1.91 percentage points behind Qwen (95% interval from resampling whole batches, −2.95 to −0.87 points). The table includes failures and excludes 24 calls to choose the cutoff (12,697 Llama tokens).

### Can we save total tokens too?

For repeated tasks with labeled examples, a small CPU classifier can answer before either chat model sees the text. We trained the same word and character classifier used above on the 1,827 remaining distinct UCI sentences, excluding both earlier sets by case-folded text. We calibrated on the earlier 576 examples, then reused the same 576 evaluation cases as the table. This follow-up was designed after the first experiment. It is an exploratory comparison on a familiar test set.

| Strategy | Correct ↑ | Reviews sent to Qwen ↓ | Language model tokens ↓ |
|---|---:|---:|---:|
| Local classifier only | 491/576 (85.2%) | 0 | 0 |
| Local classifier with Qwen | 557/576 (96.7%) | 273 | 7,285 |
| Qwen 27B alone | 573/576 (99.5%) | 576 | 13,495 |

At the 2% calibration target, the classifier kept 303 answers and missed 17 of them. That is a **5.6%** error rate among retained reviews, higher than the target. Qwen missed two of its 273 referrals. The hybrid finished 2.78 points behind Qwen (paired 95% batch bootstrap interval −4.34 to −1.39) while using **46.0% fewer language model tokens**. Each of the 24 original batches required a Qwen call, with only its unresolved items. Qwen used 6,403 input and 882 output tokens. This saves inference tokens at the expense of labeled training examples and CPU work. A new domain needs a new evaluation.

**How much time did this save?** We timed all 24 test batches again on the [same Mac as the question benchmark](methods.md#does-the-extra-work-save-time). A direct Qwen pass took 158.7 seconds. Llama alone took 29.2. Llama plus selective Qwen took 93.0 seconds (41.4% saved), and Qwen on just the classifier referrals took 84.2 seconds (47.0% saved before CPU work).

Reading the archive, training the CPU classifier, calibrating and scoring took 17.1 seconds on first use, including imports. Charging all of it to this one run gives **101.3 seconds, 36.2% saved**. The median of five additional runs in a warmed Python process was 0.65 seconds for the same preparation. The Llama policy assumes its cutoff is already fitted. The comparison excludes human labeling time and initial model loading.

Use the review archive below and the {download}`specialist referral calls <assets/prefilter.jsonl>`. Replay retrains the specialist and verifies all referred IDs. The second command makes new local calls.

```sh
uv run --no-project --with scikit-learn==1.10.0 python -m benchmarks.prefilter .benchmarks/reviews.zip --rescore docs/assets/prefilter.jsonl
uv run --no-project --with scikit-learn==1.10.0 python -m benchmarks.prefilter .benchmarks/reviews.zip --output .benchmarks/new-prefilter.jsonl
```

### Reproduce the comparison

Download the {download}`Llama outputs and scores <assets/router-small.jsonl>`, {download}`Qwen outputs <assets/router-large.jsonl>` and {download}`matched referral diagnostic <assets/router-matched.jsonl>`, or use the files included in the source checkout. The scorer recomputes the cutoff, referral indices and paired intervals. It uses the saved label probabilities. Two unparseable echoes were replaced with a marker and their original hashes. Both scored zero before and after removal.

```sh
mkdir -p .benchmarks
curl -fsSL 'https://archive.ics.uci.edu/static/public/331/sentiment+labelled+sentences.zip' -o .benchmarks/reviews.zip
python -m benchmarks.cascade .benchmarks/reviews.zip --rescore docs/assets
```

To repeat inference, use the [same Ollama models and settings](scale.md#repeat-with-local-models) and a new output directory. This script requests token probabilities from Ollama directly. The general `ask` interface does not assume that every provider returns calibrated scores.

```sh
python -m benchmarks.cascade .benchmarks/reviews.zip --output .benchmarks/new-cascade
```

Each method uses the same strict check for labels. Keep separate examples for choosing a cutoff and measuring how well it works.
