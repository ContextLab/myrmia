# Can Myrmia read a whole paper in a 4K window?

[Open the latest ten pairs](http://127.0.0.1:47858/#relate-paper02/1/oz), [the paragraph repair](http://127.0.0.1:47855/#relate-paper06/1/oz) or [the original run](http://127.0.0.1:47854/#relate-paper06/1/oz). Open **User request** to read exactly what the user sent. **Assignment** shows the instructions Myrmia recovered. **Selected text** shows what it kept from the paper. **Final call** shows what the answering model actually saw. Open **Compare other runs** for the same question with the entire paper in one call. You can leave a note on any step.

## Results

The reader in the third batch preserved the full assignment on ten of ten questions, up from one. Five of sixteen supporting paragraphs still arrived incomplete or were absent. The small window scored higher on average, but more full-window answers failed the format check. **These runs do not establish equal answer quality.**

| Run | Complete paragraphs | Answer F1 | Evidence F1 | Text evidence F1 | Invalid format | Calls | Largest input |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original 4K | 7/16 | .125 | .207 | .230 | 2 | 210 | 2,796 |
| Original 16K | 16/16 | .047 | .123 | .123 | 7 | 10 | 8,499 |
| Paragraph repair 4K | 10/16 | .157 | .327 | .380 | 1 | 208 | 2,834 |
| Second comparison 16K | 16/16 | .068 | .102 | .102 | 5 | 11 | 8,499 |
| Speaker check 4K | 11/16 | .141 | .379 | .448 | 1 | 219 | 2,837 |
| Third comparison 16K | 16/16 | .060 | .092 | .102 | 6 | 10 | 8,499 |

All three batches ran all ten questions in both windows. All sixty histories finished. The second and third batches reused the questions after development. Even the unchanged full-input comparison varied. Each batch had a separate model and file check, then an offline replay using saved replies. The replays matched all 673, 674 and 693 events respectively, apart from the time of recording.

On the first run the smaller window scored higher on six answers, lower on two and tied on two. On evidence it scored higher on three, lower on two and tied on five. For the second run the answer counts were six higher, one lower and three ties. For evidence they were five higher, two lower and three ties. In the third run the answer counts were five higher, two lower and three ties. Evidence scores were higher on seven and tied on three. Answer scores were the same with text-only and full evidence. The text-only comparison removes captions from the evidence score.

## The latest run

After we saw how often Markdown triggered a zero score, two fresh reviewers read the original papers and the final pair of answers to each question. They saw the benchmark reference and shuffled replies without the method names. They judged whether each reply substantially answered the question without a significant factual error. They set aside formatting and citation IDs. Both credited **7 of 10** full-input answers. They credited **9 and 8 of 10** small-window answers. They disagreed about whether the 4K reply to paper 6 covered enough evaluation methods and described the origin of skill ratings accurately. These retrospective judgments supplement the official scores. They do not establish an advantage on new papers or measure whether another program could use the replies.

The [speaker check](content-directions.md) was added after the second batch. In the third, 147 instruction calls proposed twelve possible directions. Eight matched the originals exactly and uniquely and passed the check. All eight came from the user’s request. The fallback still kept the other questions. None of the pasted papers supplied an instruction that passed the check.

[Paper 2](http://127.0.0.1:47858/#relate-paper02/79/walk) shows why the raw averages can mislead. Both writers answered “Twitter” and cited E15. The full-input response used Markdown fences and received zero. On [paper 5](http://127.0.0.1:47858/#relate-paper05/66/walk), the third 4K writer declined to pick a setting. The 16K writer chose multi-domain. The reference favors single-domain. Neither answer matched that choice.

## What went wrong in the first two batches

The first ten questions each had an answer format instruction between the question and the pasted paper. All 147 attempts to identify instructions returned empty lists. The fallback preserved the opening question but cut through the next paragraph in nine cases. All ten final writers saw the full instruction elsewhere. That does not establish whether the earlier cut affected their answers.

[Paper 6, step 41](http://127.0.0.1:47854/#relate-paper06/41/walk) illustrates a different loss. A reader located part of a supporting paragraph. [Step 65](http://127.0.0.1:47854/#relate-paper06/65/walk) sent less than half of it to the writer and dropped its identifying label. The answer omitted that citation.

The change lets a boundary excerpt finish its paragraph when it fits the measured allowance. After choosing evidence, Myrmia can also use leftover room to finish partial paragraphs if there is too little space to ask for a checklist. Earlier selections stay intact. The original files and messages never change.

Two offline checks separated the effects. Extending the edges restored ten complete assignments, up from one. Holding the original assignments and reading choices fixed, spending room on complete paragraphs early lost one previously complete paragraph while gaining another. Spending it last preserved all seven and completed three more. These counts describe selection with recorded calls. They cannot predict which text a fresh reading will select.

After the paragraph repair, [step 67 on paper 6](http://127.0.0.1:47855/#relate-paper06/67/walk) preserved the whole paragraph and its label, E11. [The writer](http://127.0.0.1:47855/#relate-paper06/70/walk) cited it, along with other paragraphs outside the reference set. It wrapped the JSON in Markdown. Both answers to that question scored zero for format. All invalid responses across these runs used Markdown fences. No one stripped those fences or supplied an answer.

In the second batch all 147 attempts to identify instructions again returned empty lists. The fallback recovered the full instructions in these ten cases. A correction far from either end can still be missed.

Two examples show why it helps to inspect the final call.

- [Paper 5](http://127.0.0.1:47855/#relate-paper05/62/walk) got the requested setting right. In its explanation the writer claimed that performance was worse than most earlier models. Paragraph E39, which the writer received and cited, says it was better.
- [Paper 10](http://127.0.0.1:47855/#relate-paper10/60/walk) received zero answer credit. The answer named a method that paragraph E63 explicitly compares with BERT and the proposed model. The reference answer names only versions of BERT. Whether the answer is complete is a separate question.

## What the scores mean

QASPER gives each paper a set of questions, reference answers and supporting paragraphs. The [published scorer](https://github.com/allenai/qasper-led-baseline/blob/afd0fb96bf78ce8cd8157639c6f6a6995e4f9089/scripts/evaluator.py) measures how much the words in an answer overlap with a reference and how closely the cited paragraphs match the annotated set. Both scores range from zero to one. The scorer can give credit to an answer that reaches the wrong conclusion. An invalid response format scores zero even if the reader can understand the answer. The tests passed the returned string unchanged to the existing benchmark parser.

Separately, we counted a paragraph as delivered only when all its original words and the matching ID appeared together in a single original range sent to the writer. We counted distinct supporting paragraphs once per question. Sixteen could be located exactly. One additional paragraph in paper 4 could not be mapped to the rendered paper. All ten questions had supporting evidence. Partial text or another paragraph can still suffice.

## Reproduce the comparison locally

Use the existing [QASPER training archive](https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-train-dev-v0.3.tgz) and the pinned scorer above. Place `qasper-train-v0.3.json` and `evaluator.py` in `.benchmarks/spending/`. The scripts check both files against the repository manifest. This example uses the local Qwen model and tokenizer described in [Finding connections across long inputs](content-relationships.md). Run the commands from the repository root with an unused destination. Preparation and scoring use no inference. Only the second command starts the experiment.

```sh
python3 -m examples.content.paper_scores prepare .benchmarks/new-papers
python3 -m examples.content.paper_run .benchmarks/new-papers
python3 -m examples.content.paper_scores score .benchmarks/new-papers
python3 -m examples.content.paper_report .benchmarks/new-papers
python3 -m examples.content.serve .benchmarks/new-papers/recordings --port 47856
```

The sample uses QASPER v0.3 training data. No validation questions were used. It skips the first twelve papers in the existing ID order and the short-paper sample. For each remaining paper it takes the first question by the same ID ordering. It stops after ten rendered papers of 16,000 to 45,000 bytes with messages between 4,600 and 9,000 model tokens. The actual messages span 5,289 to 8,363 tokens. Each contains the original question, the existing output instructions and the paper, including numbered paragraphs and captions. The files stay local.

Each pair started from two empty histories. The first method alternated. The navigator used a 4,096-token context window and the direct comparison used a 16,384-token window. Both allowed 512 output tokens initially, with automatic length retries when space permitted. The runner received the messages alone. The grading program opened the answer key separately after the whole batch exited. The records include unsuccessful calls and retries.
