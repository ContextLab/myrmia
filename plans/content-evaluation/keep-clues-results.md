# Can we restore the writer's missing quotations?

**Yes for the final comparison’s selections on these inputs.** The [ordinary reader](fresh-results.md) made 255 selections across 40 attempts. Its writers received 224 intact. The new messages can include all 255 while keeping every word previously shown. Whether this improves the answers still needs a model test.

[Plan](keep-clues.md) · [Per-attempt measurements](keep-clues.csv) · [Packing code](keep_clues.py) · [Checks](score_keep_clues.py)

| Input | Selected locations missing | Direct locations missing | Intact marked passages | Requirements shown together |
|---|---:|---:|---:|---:|
| Ordinary | 31 / 255 | 281 / 813 | 132 / 190 | 59 / 98 |
| Add within 2,816 tokens | 16 / 255 | 256 / 813 | 136 / 190 | 61 / 98 |
| Add within 3,008 tokens | 0 / 255 | 180 / 813 | 141 / 190 | 61 / 98 |

The ordinary messages contained 9 partial marks and missed 49 entirely. At 2,816 tokens the counts were 10 and 44. At 3,008 they were 15 and 34. Seven missing passages and two partial passages became complete. Eight more missing passages became partial.

The final comparison's selections and the earlier readers' direct matches can overlap. The final two columns use the non-paper subset. The first readers had already found words inside 31 of the 58 incomplete or missing marks. The [later attempt to spot mistakes](draft-check-results.md) reached only three.

We replayed all the original calls from the physical recording twice, rebuilding ordinary messages on fresh trees. Both replays matched the originals byte for byte. A separate calculation tried both limits after each ordinary selection. The new messages reproduced exactly and the checks verified source ranges against original bytes. There were no new model replies. The higher limit changed 30 of 40 messages and added 6,316 input tokens in total. At 2,816 tokens, 20 messages changed and the total rose by 1,573 tokens.

The 3,008-token messages added unseen words from 17 marks, including 12 for parts that lacked two passing grades. Nine additional marks became fully visible. Both [B](http://127.0.0.1:47880/#call/507) and [O](http://127.0.0.1:47880/#call/541) would now receive the words identifying the Blue Pearl as the source of rowing strength. B gets only the short clause. O gets surrounding text too. Neither receives the entire marked passage. The smaller allowance left that clue out of both messages.

Only 3,008 meets all the [conditions for a writing test](keep-clues.md#decide-before-a-model-trial). For this model and template the prior physical exchanges had 23 framing tokens. Reserving 64 still allows 1,024 output tokens at 4,096. The general reader continues to reserve 256. This is a test of what would fit on the recording Mac.

Run `PYTHONPATH=. python3 -B plans/content-evaluation/test_keep_clues.py` for isolated tests. After the replay we added two tests for an empty selection and dense multibyte text. The plan, packer, replay and all sealed messages stayed unchanged. To verify the sealed replays on the recording Mac, run these commands from the repository root.

```sh
export PYTHONPATH="$PWD"
lab=.benchmarks/content-lab
py=$lab/delegation/window/env/bin/python
s=$lab/relationships
out=$(mktemp -d)
"$py" -B plans/content-evaluation/score_keep_clues.py "$s/fresh" "$s/keepclues" > "$out/check.csv"
cmp plans/content-evaluation/keep-clues.csv "$out/check.csv"
```

In the table file, `selected_before` and `selected_after` count missing selected anchors. The direct columns follow the same convention. The added column lists marks with additional visible text as requirement/entry@start-end with zero-based byte positions and an excluded end. The coverage calculation does not count a reader’s explanation as original evidence.
