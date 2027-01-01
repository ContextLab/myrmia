# What could a second reader see?

**Only rereading all the text recovered every missing passage.** Even then, for 22 of 98 requirements, no single message contained all the supporting words. A reader will have to bring distant passages together.

This was an offline test. We generated messages using the [forty original drafts](http://127.0.0.1:47880/#summary). No model answered the new messages. The [plan](second-reading.md) concerns what fits, and the previous [answer scores](fresh-results.md) stand.

| Material to reopen | Messages | Estimated input tokens | Restored out of 58 | Intact out of 190 | Together out of 98 |
|---|---:|---:|---:|---:|---:|
| Ordinary writer alone | 0 | 0 | 0 | 132 | 59 |
| Direct matches | 45 | 88,974 | 26 | 158 | 64 |
| Direct and related matches | 176 | 406,816 | 39 | 171 | 68 |
| All text | 499 | 1,358,622 | 58 | 190 | 76 |

The first two columns are additional work on all 40 attempts. The other columns count marked locations and requirements on the 30 book, code and conversation attempts. There are 95 marks per set of 15 attempts. Some locations support several requirements. Each mark counts once for each requirement it serves. Together means that one original or proposed message included every passage for that requirement in full. The draft itself never counts as source evidence.

For [the Wizard and Inga](http://127.0.0.1:47880/#call/541), the readers called the missing clue about the Blue Pearl only indirectly related. Including weaker matches restores the clue for both attempts. The scene with the Wizard still lives in a different book. Reading everything gives us both original scenes, but the reader still needs to connect them.

## Checks and limits

* [Compare each writer](second-reading.csv). B and O started with 67 and 65 intact marks. Direct matches brought them to 80 and 78. Including weaker matches gave 86 and 85. On B4, attempt B, the direct and related matches supplied one additional mark in fragments. All text gave 95 each. No broader choice lost an intact mark from a narrower one.
* The direct scan had 813 distinct matches across attempts. Of these, 281 were absent or partial. Including related matches gave 2,130, with 1,384 absent or partial. A single request would need at most 53 extra messages here under the all-text choice. This is considerably more work.
* Each message kept the goal as received by the writer and its exact draft. Every rendered message fit in 2,816 tokens. Estimates include the 23 extra tokens per message observed on the earlier calls. All three methods reproduced byte for byte after reopening. We verified every supplied excerpt against the original snapshot and checked the full set of covered bytes. A preparation error prevents sealing and withholds the entire comparison.
* The mark counts describe these inputs only. The largest missing passage had 674 bytes. Even a 1,024-byte overlap cannot guarantee joint delivery of arbitrary passages. These development questions cannot establish quality on new requests.

## Reproduce

The [reader](second_reading.py) and its [tests](test_second_reading.py) work without the private recording. From the repository root run the following command.

```sh
PYTHONPATH=. python3 -B plans/content-evaluation/test_second_reading.py
```

On the recording Mac, [prepare](reopen_recording.py) two private copies and [check](check_second_reading.py) their coverage. Use the frozen interpreter and local tokenizer. Do not commit the generated messages.

```sh
set -eu
export PYTHONPATH="$PWD"
lab=.benchmarks/content-lab
study=$lab/relationships/fresh
py=$lab/delegation/window/env/bin/python
tools=plans/content-evaluation
out=$(mktemp -d)
"$py" -B "$tools/reopen_recording.py" "$study" "$out/first"
"$py" -B "$tools/reopen_recording.py" "$study" "$out/repeat"
cmp "$out/first/seal.json" "$out/repeat/seal.json"
"$py" -B "$tools/check_second_reading.py" "$study" "$out/first" > "$out/check.csv"
cmp "$tools/second-reading.csv" "$out/check.csv"
```

In the CSV, `new_bytes` counts distinct original bytes beyond the writer’s excerpts and recovered directions. `combined` also credits fragments that join without gaps. `apart` lists requirements lacking joint delivery. Missing, lost and universally missed marks use requirement/entry@start-end with a zero-based start and excluded end. A blank means none. Paper rows have no marks.
