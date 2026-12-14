# How much work can a smaller model take on?

Suppose you pay for every question you send to a large model. Could a smaller model working on your computer handle the easy ones? Try three comparisons. [Ask a paid model only when needed](#when-is-it-worth-paying-for-help), [send shorter passages](#can-the-same-model-do-better) or [share work between two local models](#what-if-both-models-run-locally).

**How to read the charts.** A hummingbird marks where Myrmia helps choose an answer or find a passage. The other bars show models answering directly. Moving a slider uses saved responses, so you can explore without paying for calls.

```{raw} html
<div id="model-key"></div>
```

## When is it worth paying for help?

If you could pay for a second opinion on only half the questions in a quiz, which ones would you pick? We used three public quizzes with answer keys. That lets us count how often the paid model corrects a mistake and how often it replaces a good answer with a bad one.

- **[ARC-Challenge](https://huggingface.co/datasets/allenai/ai2_arc)** asks school science questions that tripped up simpler methods.
- **[OpenBookQA](https://huggingface.co/datasets/allenai/openbookqa)** asks how a scientific fact applies to a situation. We give the choices without the supporting fact.
- **[CommonsenseQA](https://huggingface.co/datasets/tau/commonsense_qa)** tests everyday knowledge when several answers sound plausible.

We chose **OpenJev Flash 9B** because it runs locally and scores each choice. **Kimi K3.1 Pro** is the paid alternative. We asked both models every question independently. Myrmia’s `openjev_choice` returns Flash’s choice and score. For the mixed row we applied our own rule to those records. Keep Flash’s choice when its score reaches 0.90. Otherwise use Kimi’s answer. That minimum score is the **cutoff**.

We picked the cutoff using 96 questions, then tested it on **96 different questions**, 32 per test. The second round tells us how well the rule carried over. Compare the number right with the number of paid calls. Move the slider to see which answers change.

```{raw} html
<section id="frontier" class="experiment" aria-label="Compare paid and local answers">
  <div class="pair">
    <label>Questions<select id="sample"><option value="repeat">New questions</option><option value="pilot">First round</option></select></label>
    <label>Test<select id="subject"><option value="all">All three tests</option><option value="arc">ARC-Challenge</option><option value="book">OpenBookQA</option><option value="cs">CommonsenseQA</option></select></label>
  </div>
  <div class="legend">Correct answers <span>↑ Higher is better</span></div>
  <p class="caption" id="setting"></p>
  <div id="answers" class="bars"></div>
  <div class="legend">Flash + Kimi <span>Compared with Kimi alone</span></div>
  <div class="stats" aria-live="polite">
    <div>Kimi calls ↓<strong id="requests"></strong></div>
    <div>API savings ↑<strong id="reduction"></strong></div>
    <div>Cost per 1,000 ↓<strong id="projection"></strong></div>
  </div>
  <label class="slider" for="confidence">Keep Flash answers scoring at least <output id="threshold" for="confidence"></output></label>
  <input type="range" id="confidence" min="0" max="100" value="90">
  <p id="explanation"></p>
  <button type="button" id="reset-rule">Reset to the tested rule</button>
  <details id="prices">
    <summary>Check the bill or change prices</summary>
    <p>USD per million tokens. A token is a small piece of text. Providers can charge different prices for the prompt and the reply.</p>
    <div class="pair">
      <label>Kimi input<input id="rate-in" type="number" min="0" step="0.01" value="1.90"></label>
      <label>Kimi output<input id="rate-out" type="number" min="0" step="0.01" value="9.50"></label>
    </div>
    <p id="invoice"></p>
    <p class="caption">Per 1,000 assumes the same mix of questions and answer lengths. Change prices to see how the bill moves. Scores stay fixed.</p>
  </details>
</section>
```

**What did 40 paid calls buy?** We collected all 96 Kimi answers for comparison. The rule would have sent 40 questions to Kimi. On those 40, Kimi fixed four of Flash’s mistakes and turned two correct answers into errors. Both models got 30 right and missed the same four. Across all 96 new questions, Flash got 87 right, the combination got **89**, and Kimi got **90**.

The combination would cost $0.00929 versus $0.02262 for Kimi alone, a **59% saving**. That’s about 14 cents saved per thousand short questions. Flash still uses your computer’s time and power. Adding up the individual calls gives 28 seconds for Flash, 74 for the combination and 101 for Kimi.

The first round looked better. The combination and Kimi both scored 92/96. Only the second round tests the rule on unseen questions. Moving the slider explores alternatives after seeing the answers. Myrmia’s [automatic planning helper](routing.md#openjev-flash) never sends a question to Kimi on its own.

### How do published models score?

[Meta’s Llama 3 report, Tables 11 and 12](https://arxiv.org/pdf/2407.21783#page=31) gives accuracy for three pretrained models on larger samples with different prompts. Use those figures for context. **Only the last three rows use our exact questions.**

We took 32 questions each from the ARC-Challenge and OpenBookQA test sets and the CommonsenseQA validation set. Flash scored the available choices. Kimi had to return the correct letter. Flash + Kimi used the cutoff we chose in the first round.

| Accuracy by model | ARC-Challenge ↑ | OpenBookQA ↑ | CommonsenseQA ↑ |
|---|---:|---:|---:|
| Meta · Llama 3 8B, pretrained | 79.7% | 45.0% | 75.0% |
| Meta · Llama 3 70B, pretrained | 92.9% | 47.6% | 84.1% |
| Meta · Llama 3 405B, pretrained | 96.1% | 49.2% | 85.8% |
| Our sample · Flash | 100% | 87.5% | 84.4% |
| Our sample · Myrmia with Flash + Kimi | 100% | 90.6% | 87.5% |
| Our sample · Kimi | 100% | 93.8% | 87.5% |

**Read across the three tests.** On ARC, seven paid calls changed no grades. On OpenBookQA, 15 calls gained one correct answer. Each question here moves the score by 3.125 percentage points. Our perfect score on 32 ARC questions cannot establish a lead over a model tested across the benchmark. [Meta’s Table 2](https://arxiv.org/pdf/2407.21783#page=3) also reports 96.7% on ARC for both GPT-4o and Claude 3.5 Sonnet without worked examples.

## Can the same model do better?

Suppose you need a name buried in a library of novels. A long prompt costs more to send, and unrelated passages may distract the model. We wrote [16 questions about 14 Oz novels](benchmark.md#find-a-needle-in-the-oz-novels) to test whether finding the right page first solves both problems.

Each question includes a phrase from the book. For example, who was the “rich Munchkin himself”? In one attempt we hid the relevant passage among 19 others. In the other, Myrmia searched all 341 chapters for the phrase and sent just the matches. A model gets one answer per attempt. Here **Boq** earns credit. Two questions require two names or facts in the requested order.

Compare each model with itself. The first chart counts exact answers. The second shows how much text we paid Kimi to read. A [separate experiment](oz-results.md) also checks citations.

```{raw} html
<section class="experiment" aria-label="Oz answers and cost">
  <div class="legend">Correct answers <span>↑ Higher is better</span></div>
  <div id="books" class="bars"></div>
  <div class="legend">Kimi input tokens <span>↓ Lower is better</span></div>
  <div id="volume" class="bars"></div>
</section>
```

Llama 3.2 3B went from **10 to 13 correct**, including both questions that linked two books. Indexing the collection took 37 seconds once. The 16 short calls took another 5.5 seconds, compared with 242 seconds for the long calls.

Kimi got **16/16 both ways**. Short excerpts cut the bill from **$0.3715 to $0.0104**. A larger model on a GPU server, Qwen4 35B A3B, also got 16/16 with long prompts.

Exact phrases make search unusually effective. On [HotpotQA](benchmark.md#a-harder-test-with-hotpotqa), where the clues are less obvious, having two readers select evidence **hurt** Qwen’s score. Check that readers keep the facts the final writer needs.

## What if both models run locally?

Suppose both models fit on your computer. Can you get close to Qwen’s accuracy while waiting less for answers? We compared **three ways to answer the same questions**.

- **Llama 3B alone** answers every question once. It’s the fastest option in our timed sample.
- **Myrmia with Llama and Qwen** starts with Llama. Myrmia keeps answers that score high enough and asks Qwen to answer the rest independently.
- **Qwen 27B alone** answers every question once. It scored highest across all three quizzes at the starting settings.

We used 256 new questions from each of the three quizzes above. We recorded two Llama answers (original and reordered choices) and one Qwen answer per question. That gave us **768 questions × 3 attempts = 2,304 calls**. The chart replays [Myrmia’s delegation rule](methods.md#how-the-policy-learns) on those answers. It counts only the calls each strategy would need. This tests Myrmia’s `DelegationPolicy` separately from the planning and review steps of `myrmia.ask()`.

**Try the slider.** Myrmia learns a minimum Llama score from 512 practice questions on the other two quizzes. A 2% limit allows up to ten cases where accepting Llama would lose a correct Qwen answer. Relax the limit to try keeping more Llama answers on the 256 new questions. Only the Myrmia row changes.

```{raw} html
<section class="experiment" aria-label="Compare local models with Myrmia delegation">
  <div class="pair">
    <label>Test<select id="bench"><option value="arc">ARC-Challenge</option><option value="book">OpenBookQA</option><option value="cs">CommonsenseQA</option></select></label>
    <label>Myrmia’s rule<select id="strategy"><option value="single">Check Llama’s score</option><option value="double">Also reorder choices</option></select></label>
  </div>
  <p id="rule" class="caption"></p>
  <div class="legend">Correct answers <span>↑ Higher is better</span></div>
  <div class="bars" id="local-results"></div>
  <div class="legend">Myrmia’s workload <span>Compared with Qwen alone</span></div>
  <div class="stats" aria-live="polite">
    <div>Qwen calls ↓<strong id="qwen-calls"></strong></div>
    <div>Qwen tokens saved ↑<strong id="saved"></strong></div>
    <div>Total token change ↓<strong id="overall"></strong></div>
  </div>
  <label class="slider" for="risk">Allowed losses on practice questions <output id="amount" for="risk"></output></label>
  <input type="range" id="risk" min="0" max="7" value="2">
  <p id="help" aria-live="polite"></p>
  <div class="legend">Call time for 32 questions <span>↓ Lower is better</span></div>
  <div class="bars" id="local-time"></div>
  <p id="runtime" class="caption"></p>
  <button type="button" id="reset-local">Reset local comparison</button>
  <details id="ledger">
    <summary>Where did the tokens go?</summary>
    <p>Input + output tokens, including unsuccessful attempts. Lower is better for equal accuracy.</p>
    <dl><dt>Myrmia · Llama</dt><dd id="use"></dd><dt>Myrmia · Qwen</dt><dd id="big-use"></dd><dt>Myrmia total</dt><dd id="sum"></dd><dt>Qwen alone</dt><dd id="base-use"></dd></dl>
    <label class="slider" for="ratio">Assumed price per Qwen token, relative to Llama <output for="ratio" id="price"></output></label>
    <input type="range" id="ratio" min="1" max="30" value="1">
    <p id="spend"></p>
    <p class="caption">This assumes a flat price for input and output. Neither local model incurred an API charge.</p>
  </details>
</section>
```

**Across all three quizzes at the starting settings**, Myrmia got **696/768** right (90.6%), between Llama alone (551, 71.7%) and Qwen alone (708, 92.2%). It used **433 Qwen calls instead of 768**. Llama answered first on every question and supplied 335 final answers. The team processed 71% more tokens in total but took 32% less call time than Qwen on the [96 questions we timed](methods.md#does-the-extra-work-save-time).

**What if the smaller model handles most questions?** We also tried a specialist, OpenJev Flash 9B, on [96 fresh questions](methods.md#what-happened-on-fresh-questions). Flash supplied 77 final answers. Qwen handled 19. Together they matched Qwen’s 86 correct answers with 39% less call time and 45% more tokens. Flash alone got 85. That small sample leaves considerable uncertainty about how well the rule will work on another task.

[Check the data, timing, prices and scoring rules](methods.md) or download the {download}`new questions’ responses <assets/repeat.jsonl>`, {download}`first round <assets/pilot.jsonl>`, {download}`book answers <assets/haystack.jsonl>` and {download}`local comparison <assets/frontier.jsonl>`. The charts run offline.
