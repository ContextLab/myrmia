# Did a second reader catch the missing evidence?

**Rarely.** Even with every marked passage available, the second reader quoted new text from only 3 of 58 missing or partial passages. The [plan](draft-check.md) required both attempts on either B3 part 4 or C2 part 3 to quote previously unseen text from the same marked passage. Qwen made no suggestions at all on either question. We kept the drafts unchanged.

[Explore 499 calls on this Mac](http://127.0.0.1:47881/#summary) · [Counts by draft](draft-check-calls.csv) · [Every marked passage](draft-check-marks.csv) · [First reading and grades](fresh-results.md)

### Start with three checks

* [The missing pearl](http://127.0.0.1:47881/#call/161). The writer attributed successful rowing to ownership. Qwen now saw the draft and the sentence crediting the Blue Pearl with the strength to row. It returned an empty list. The [other attempt](http://127.0.0.1:47881/#call/181) did too. On C2 it saw how Python emits added lines without appending a terminator. All [four](http://127.0.0.1:47881/#call/95) relevant checks (95, 96, 112 and 113) were empty. Across both drafts for B3 and C2, all 73 messages got the same one-token reply, `[]`. Quotation validation never came into play.
* [The wrong sound](http://127.0.0.1:47881/#call/55). Qwen identified a real mistake. The writer kept Kit’s bakery story playing but described the pool sound. Qwen correctly recovered two strokes of a scraper. The writer had already received the passage. In the [next call](http://127.0.0.1:47881/#call/56) a reader working on another portion concluded that the device was invented.
* [Counting chairs](http://127.0.0.1:47881/#call/498). The quotation restored the revised rule. It reached two missing marks. The change proposed alongside it still counted from the wrong chair. The correct starting point appeared in [a different portion](http://127.0.0.1:47881/#call/496). The other attempt [saw the revised rule](http://127.0.0.1:47881/#call/493) and returned an empty list.

### Where the evidence disappeared

We kept all 40 earlier Myrmia answers. For each one, we gave Qwen the exact [prepared messages](second-reading-results.md) in order. Each included the request as received by the writer, its answer and one portion of the originals. Qwen had no access to other readers’ work during this check.

| Earlier omission | Marks | Quoted unseen text | Intact after reopening nearby text |
|---|---:|---:|---:|
| Books | 20 | 0 | 1 |
| Python | 36 | 1 | 1 |
| Conversations | 2 | 2 | 2 |
| B attempts | 28 | 2 | 2 |
| O attempts | 30 | 1 | 2 |
| Both judges accepted this part | 25 | 0 | 0 |
| At least one judge rejected this part | 33 | 3 | 4 |
| **All** | **58** | **3** | **4** |

The rows give three different breakdowns of the same 58 marks. The paper requests have no passage marks. The CSV lists one row per marked location, attempt and requirement. The 58 include repeat uses of the same original text. They cover 36 distinct intervals across attempts.

For 46 of the 58 marks, every message showing the complete passage got an empty list. Of the remaining 12, seven had a valid location proposed in a message containing the mark. Just [one Python quotation](http://127.0.0.1:47881/#call/203) and the print rule overlapped unseen marked bytes. The fourth intact recovery was in B2, where a quotation ended two bytes before a mark. Combining fragments restored no further marks. All marks were individually available for 61 of 98 requirements after reopening, up from 59. Both gains came from the same quotation in H5 attempt B, parts 2 and 3. Only part 3 belonged to the 22 requirements whose marks had never been shown together. This counts access across messages, without implying a writer connected them.

### Why more lenient matching would not solve this

Of the 499 calls, 440 produced an empty list. The other 59 produced 108 proposals. The program located 62 exact quotations, including 33 that contained words outside the original writer excerpts. In 34 cases the named entry was unavailable, and in 12 the proposed words did not occur exactly in the named entry. For example, paper paragraph numbers were often confused with the stored entry number. On the closed recording, 31 rejected quotations could be located exactly once elsewhere in the same message’s originals. Accepting those would add zero direct hits or intact marks. We left all rejections in place.

The 12 previously complete answers drew 38 proposals on 10 drafts. An [independent AI review](draft-check-review.csv) judged 34 false alarms, three uncertain and one useful timing detail. Of the 17 with verified locations, 14 were false alarms, two uncertain and one useful. Compare [a superseded printing schedule](http://127.0.0.1:47881/#call/226) and [the timing detail](http://127.0.0.1:47881/#call/329). This was a retrospective assessment. All earlier grades stand.

### Recording

The unattended run used local Qwen `qwen4:35b-a3b-dflash2-nvfp4` alone. All 499 physical calls replayed and independently matched the original messages and replies. They used 1,358,622 input tokens and 13,632 output tokens with no cutoffs or malformed arrays. The run lasted from 01:10:43 to 20:09:06 UTC on 1 January 2027. About 17 hours 55 minutes went to waiting for local capacity and checking again. The actual requests took 29 minutes 45 seconds altogether. No one inspected or guided the run while it was active.

On the recording Mac use `Open Draft Checks.command` under `.benchmarks/content-lab/relationships`. For a fresh verification from the repository root use the following commands.

```sh
export PYTHONPATH="$PWD"
lab=.benchmarks/content-lab
study=$lab/relationships/recheck
py=$lab/delegation/window/env/bin/python
tools=plans/content-evaluation
out=$(mktemp -d)
"$py" -B "$tools/score_draft_check.py" "$study" "$out/scores"
cmp "$out/scores/calls.csv" "$tools/draft-check-calls.csv"
cmp "$out/scores/marks.csv" "$tools/draft-check-marks.csv"
"$py" -B "$tools/report/recheck.py" "$study" --port 47881
```

The [quotation checker](draft_check.py), [unit tests](test_draft_check.py) and [scoring code](score_draft_check.py) are in the repository. Large original files, private recordings and feedback stay local. This study tested the reader’s proposals. The same-model quality goal remains open.
