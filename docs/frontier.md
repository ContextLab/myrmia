# How much work can a smaller model take on?

**Can a local model cut your API bill?** On 96 new questions, OpenJev Flash answered 87 correctly. Letting it ask Kimi for help raised that to **89**, one short of Kimi alone. The combined approach used **59% less API credit**.

**Can the same model do better?** On [16 questions about the Oz books](#can-the-same-model-do-better), Llama got three more answers right when Myrmia found the relevant pages first.

## When is it worth paying for help?

We chose Flash 9B because it runs on a laptop and gives each answer a score. Kimi K3.1 Pro gives us a strong paid comparison. Each set has 32 science questions from ARC-Challenge, 32 from OpenBookQA and 32 everyday reasoning questions from CommonsenseQA.

```{raw} html
<section id="frontier" class="experiment" aria-label="Compare paid and local answers">
  <div class="pair">
    <label>Questions<select id="sample"><option value="repeat">New questions</option><option value="pilot">First round</option></select></label>
    <label>Test<select id="subject"><option value="all">All three tests</option><option value="arc">ARC-Challenge</option><option value="book">OpenBookQA</option><option value="cs">CommonsenseQA</option></select></label>
  </div>
  <div class="legend">Correct answers <span id="setting"></span></div>
  <div id="answers" class="bars"></div>
  <div class="stats" aria-live="polite">
    <div>Paid calls<strong id="requests"></strong></div>
    <div>API savings<strong id="reduction"></strong></div>
    <div>Per 1,000 questions<strong id="projection"></strong></div>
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

The **score cutoff** is the minimum score we accept from Flash. Below it, we use Kimi’s answer. We chose 0.90 after seeing the first round, where both approaches scored 92/96. We kept that rule for the new questions. Moving the slider explores other choices on answers we already know.

We paid for **every** Kimi answer to make a fair comparison. The chart counts only the calls each approach would need in use. The local model still takes time and power. On the new questions, calls took 28 seconds for Flash, 74 seconds for the combination and 101 seconds for Kimi, added up one at a time.

These are small samples. A one-answer gap leaves plenty of uncertainty. This rule applies to fixed choices. Myrmia’s [automatic planning helper](routing.md#openjev-flash) never sends a question to Kimi on its own.

## Can the same model do better?

The Oz test asks for details hidden in 14 real novels. Each question includes an exact phrase. One version gives the model 20 passages, including the answer. In the other, Myrmia searches the entire collection and sends just the matches. Both give the model one attempt.

```{raw} html
<section class="experiment" aria-label="Oz answers and cost">
  <div class="legend">Correct answers <span>14 single-book · 2 across books</span></div>
  <div id="books" class="bars"></div>
  <div class="legend">Kimi input tokens <span>Fewer cost less</span></div>
  <div id="volume" class="bars"></div>
</section>
```

Llama 3.2 3B went from **10 to 13 correct**, including both questions that linked two books. Indexing the collection took 37 seconds once. The 16 short calls took another 5.5 seconds, compared with 242 seconds for the long calls.

Kimi got **16/16 both ways**. Short excerpts cut the bill from **$0.3715 to $0.0104**. A larger model on a GPU server, Qwen4 35B A3B, also got 16/16 with long prompts.

Exact phrases make search unusually effective. On [HotpotQA](benchmark.md#a-harder-test-with-hotpotqa), where the clues are less obvious, having two readers select evidence **hurt** Qwen’s score. Check that readers keep the facts the final writer needs.

## What if both models run locally?

Asking a smaller model first can save time even when it processes more text. Here we tried Llama 3.2 3B and Qwen 3.8 27B on **768 different questions**. For each question we asked Llama twice, changing the order of the choices, and Qwen once. That makes **2,304 recorded calls**.

```{raw} html
<section class="experiment" aria-label="Local model accounting">
  <div class="pair">
    <label>Test<select id="bench"><option value="arc">ARC-Challenge</option><option value="book">OpenBookQA</option><option value="cs">CommonsenseQA</option></select></label>
    <label>Llama attempts<select id="strategy"><option value="single">Answer once</option><option value="double">Check reordered choices</option></select></label>
  </div>
  <div class="bars" id="local-results"></div>
  <label class="slider" for="risk">Mistakes allowed on practice questions <output id="amount" for="risk"></output></label>
  <input type="range" id="risk" min="0" max="7" value="2">
  <p id="help"></p>
  <p id="runtime"></p>
  <details id="ledger">
    <summary>Where did the tokens go?</summary>
    <p>Input + output, including unsuccessful attempts</p>
    <dl><dt>Llama calls</dt><dd id="use"></dd><dt>Qwen follow-ups</dt><dd id="big-use"></dd><dt>Combined</dt><dd id="sum"></dd><dt>Qwen alone</dt><dd id="base-use"></dd></dl>
    <label class="slider" for="ratio">Assumed price per Qwen token, relative to Llama <output for="ratio" id="price"></output></label>
    <input type="range" id="ratio" min="1" max="30" value="1">
    <p id="spend"></p>
    <p class="caption">This assumes a flat price for input and output. Neither local model incurred an API charge.</p>
  </details>
</section>
```

We choose a cutoff using the other two tests. A mistake here means keeping a wrong Llama answer when Qwen was right. With the second check enabled, we ask Llama again only if the first score passes. Both answers must agree and clear the cutoff. Practice limits offer no guarantee on new questions.

[Check the data, timing, prices and scoring rules](methods.md) or download the {download}`new questions’ responses <assets/repeat.jsonl>`, {download}`first round <assets/pilot.jsonl>`, {download}`book answers <assets/haystack.jsonl>` and {download}`local comparison <assets/frontier.jsonl>`. The charts run offline.
