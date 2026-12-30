# Which observations reached the writer?

We replayed two completed experiments without calling a model. An ordinary navigator first looks for useful information and then chooses original excerpts for a separate writer. The new [notebook](../../docs/content.md#reopen-a-readers-findings) records every observation separately. We checked what the writer actually received before trying to change it.

| Earlier ordinary runs | Requests | Observations | One match | Several | None | At least one match visible | Located and labeled direct | Direct with a visible match |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [Earlier comparison](../../docs/content-stream.md#can-myrmia-match-the-same-model-given-everything) | 32 | 803 | 731 | 29 | 43 | 512 | 501 | 417 |
| [Reading in pairs, ordinary arm](revision-results.md) | 12 | 210 | 199 | 1 | 10 | 167 | 154 | 143 |
| Both | 44 | 1,013 | 930 | 30 | 53 | 679 | 655 | 560 |

All 960 located observations reopened after a restart. **281 had no complete match in the writer's excerpts.** This includes 95 labeled direct by Qwen. A reader may repeat a suggestion, get its meaning wrong or miss a better phrase. A writer may receive the same information in different words. This check measures the transfer of particular spans. It cannot establish that the answer needed them.

A match is a sequence of up to 60 words in a single range the reader saw, ignoring case and intervening punctuation and spacing. We preserve the navigator's non-overlapping search within each range. Identical locations in overlapping ranges count once per observation. Two entries with identical text count as different occurrences. For 14 of 30 ambiguous observations the writer saw at least one complete location. For eight it saw only some. None exceeded the ordinary four-location cutoff.

[Per-case counts](findings.csv) use the pair of study and case as the identifier. The earlier study reused short names that refer to different requests in the later study. The columns count history appends, reading groups and attempts, writing attempts, final excerpts, suggestions, locations and visibility as above. Partial means some but not all alternative locations were visible. Direct counts only located observations. All 44 writer views count, including two with no completed answer.

## Reproduce on the recording machine

From the repository root with Myrmia on the Python path, use the local archived case files and closed events. These contain the original material and are excluded from Git.

```sh
s=.benchmarks/content-lab/relationships
shasum -a 256 -c "$s"/parity/{frozen,untouched}.sha256 "$s"/revision/{frozen,untouched,replay}.sha256 >/dev/null
PYTHONPATH=. python plans/content-evaluation/findings.py "$s" > /tmp/myrmia-findings.csv
diff -u plans/content-evaluation/findings.csv /tmp/myrmia-findings.csv
```

The [audit](findings.py) creates two fresh temporary trees per case, verifies 339 appends, reconstructs 199 reading groups and checks all 203 reader and 57 writer messages, including retries, against provider requests. It reopens each notebook entry from its original and final notebook snapshots and independently locates each phrase in the case text. The 12 recovered requests include the oversized prompt in the reading. The other 32 scan the preceding history. An independent recount confirmed all rows. The notebook was built retrospectively and never participated in the recorded answers.
