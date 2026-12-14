# Can two readers keep the link between articles?

Where was the choreographer Ed Wubbe born, and which province contains that city? A reader looking for his name might keep his biography and throw away the article on Amsterdam. The [original HotpotQA experiment](benchmark.md#a-harder-test-with-hotpotqa) exposed that problem. Llama’s two readers kept all the supporting facts on only **6 of 64 questions**.

We tried a different handoff. Two Python readers each index five articles. They send the title and body words to a shared search step, preserving names that may matter to the other reader. The search rewards terms shared with the question, especially uncommon ones, and pairs in which one article mentions the other’s title. It reopens **three complete articles** for Llama in their original order, with their original sentence IDs.

The search kept all supporting facts on **49 of 64 questions**. For Wubbe, the selected articles include his birthplace in H0 and its province in D3. The original direct answer stopped at Amsterdam. Asked to cite evidence before answering, the writer returned North Holland and both references.

## What changed the answer?

All rows use Llama 3.2 3B on the same 64 questions. The first two reuse the recorded [direct and reader calls](benchmark.md#results-on-64-matched-questions). We tried the three-article search with the original answer format first. After seeing that result we tested a different prompt on both three and ten articles. It groups sentences under article headings and asks for short cited evidence before a separate answer line. Finally, we gave a fresh call the three articles and the evidence-first draft to check the answer and citations. We kept every variant, question and failure.

```{raw} html
<section class="experiment" hidden aria-label="Evidence selection and answers">
  <label>Compare approaches by<select id="passage-metric"></select></label>
  <div class="legend" id="passage-legend"></div>
  <div class="bars" id="passage-bars"></div>
  <p id="passage-note" aria-live="polite"></p>
</section>
```

**Exact support** means all the required sentences and no extras. **Both** also needs an exact answer. F1 gives partial credit on a 0–100 scale. Higher scores are better.

```{table}
:class: passage-results

| Llama 3B strategy | Exact answers | Exact support | Both | Answer F1 | Support F1 | Joint F1 |
|---|---:|---:|---:|---:|---:|---:|
| Direct · 10 articles | 17/64 | 1/64 | 1/64 | 34.98 | 20.45 | 8.86 |
| Two Llama readers | 18/64 | 2/64 | 2/64 | 39.40 | 21.54 | 12.20 |
| Search · 3 articles | 13/64 | 4/64 | 1/64 | 33.12 | 39.52 | 16.07 |
| Evidence first · 10 articles | 22/64 | 8/64 | 3/64 | 42.97 | 44.86 | 20.20 |
| Evidence first · 3 articles | 21/64 | 13/64 | 6/64 | 43.41 | 58.86 | 30.65 |
| Search + revision | 8/64 | 4/64 | 0/64 | 15.94 | 24.51 | 1.74 |
```

**Compare the two evidence-first rows.** Three articles gave one fewer exact answer, twice as many exact answer-and-evidence matches and 63% fewer reported tokens. Shortening the input fixed six answers and lost seven (two-sided paired exact *p* = 1). Against the original direct format, the shorter evidence-first version fixed ten answers and lost six (*p* = 0.45). The format and selection both changed in that comparison. These exploratory results on a small, previously examined sample give little evidence of a repeatable answer accuracy gain.

**Why did revision do so poorly?** The second call had to return sources and a separate answer. In 34 cases it completed without a unique `Answer:` line. Under the same parser as the evidence-first calls those cases earned no answer credit. Replacing the draft fixed one answer and lost fourteen. A production reviewer could keep the draft when its replacement fails the format check. We scored the replacements as returned.

## What reached the writer?

The search retained **139 of 160** labeled facts in 692 of the 2,632 sentences. The original two Llama readers retained 61 in 208 sentences. Keeping more text helps preserve evidence and makes each writer prompt longer than a short list of selected sentences. **All facts** counts questions where the writer saw every required sentence. **Unseen** counts responses citing at least one sentence absent from the writer’s input.

```{table}
:class: passage-effort

| Llama 3B strategy | Model calls ↓ | Reporting usage | Reported tokens ↓ | Seconds ↓ | All facts ↑ | Unseen ↓ |
|---|---:|---:|---:|---:|---:|---:|
| Direct · 10 articles | 64 | 64/64 | 111,761 | 124.65 | 64/64 | 5/64 |
| Two Llama readers | 192 | 191/192 | 134,021 | 152.88 | 6/64 | 36/64 |
| Search · 3 articles | 64 | 64/64 | 35,527 | 37.72 | 49/64 | 12/64 |
| Evidence first · 10 articles | 64 | 62/64 | 104,156 | 158.59 | 64/64 | 1/64 |
| Evidence first · 3 articles | 64 | 63/64 | 38,656 | 62.81 | 49/64 | 0/64 |
| Search + revision | 128 | 125/128 | 83,026 | 165.97 | 49/64 | 1/64 |
```

The adapter dropped text and token counts when a call reached 128 output tokens. Every such call remains in the denominator and elapsed time. A failed draft supplied empty text for revision. The revision row includes both calls, reusing the same first call as the three-article evidence-first row. Counting only citations the writer could see lowers joint F1 for the original two Llama readers from 12.20 to 11.57 and leaves all other rows unchanged.

The benchmark uses a fixed Myrmia plan with two scripted indexing tasks and one scripted merge per search. The table counts model calls only. Times include those Python tasks and vary with model loading and other activity. We ran each new variant in a separate block. When packaging the selector we moved word splitting from the readers into the merge. Every selection and prompt hash still matches. Timings describe the recorded runs only.

## Try the selector

Call `select_articles` on a short list of candidates. It compares every pair locally and returns titles in input order. It has no answer key. This example uses two articles to show how a link survives the search.

```python
from myrmia import select_articles

articles = {
    "Lakes": "The park has several lakes.",
    "Juniper": "Rowan wrote Juniper.",
    "Rowan (author)": "Rowan was born in Port.",
    "Weather": "The sky is clear.",
}
question = "Where was the author of Juniper born?"
titles = select_articles(question, articles, limit=2)
assert titles == ["Juniper", "Rowan (author)"]
```

## Replay the scores

Follow the [HotpotQA setup](benchmark.md#replay-and-rerun) for the validation file. From a source checkout, run `python -m benchmarks.passage .benchmarks/hotpot.jsonl` without a model server. Replay checks the sample, article selections, exact prompt hashes and usage fields against the saved records. It recomputes the answers, supporting references and scores. As in the original benchmark, the traces cannot rule out server-side truncation.

The checkout includes {download}`the baseline <assets/hotpot-llama3.jsonl>`, {download}`search <assets/passage.jsonl>`, {download}`all ten articles with evidence first <assets/passage-all.jsonl>`, {download}`three articles with evidence first <assets/passage-linked.jsonl>` and {download}`revision <assets/passage-revision.jsonl>`. These derived records use Yang et al.’s [HotpotQA](https://hotpotqa.github.io/) under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

To repeat the four new variants, use local Ollama with `llama3.2:3b` (digest beginning `a80c4f17acd5`). The commands make 256 local calls at temperature zero. Each output needs a fresh path.

```sh
out=.benchmarks/passages
mkdir -p "$out"
cp docs/assets/hotpot-llama3.jsonl "$out"
python -m benchmarks.passage .benchmarks/hotpot.jsonl --collect original --output "$out/passage.jsonl"
python -m benchmarks.passage .benchmarks/hotpot.jsonl --collect linked --output "$out/passage-linked.jsonl"
python -m benchmarks.passage .benchmarks/hotpot.jsonl --collect all --output "$out/passage-all.jsonl"
python -m benchmarks.passage .benchmarks/hotpot.jsonl --collect revision --assets "$out" --output "$out/passage-revision.jsonl"
python -m benchmarks.passage .benchmarks/hotpot.jsonl --assets "$out"
```
