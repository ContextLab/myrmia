# Can Qwen choose the right files on new requests?

**31 of 40 exact lists. Keep the classifier disabled.** The existing reader got 20 right. The [public result](../name-results/README.md) of 92/94 did not carry over. The harness omitted a required choice on every failed request. The model also proposed nine paths the user never requested. This experiment ended at intake. It wrote no user files and says nothing about successful delivery or recovery.

[Explore all 40 calls in order](walkthrough.html) · [Frozen decision rule](../name-holdout.md) · [Runner](../../../benchmarks/name_holdout.py) · [Offline verification](../../../benchmarks/holdout_report.py)

Download the HTML and open it locally. Start with the original user request. Expand the spans, system message and payload to inspect how Myrmia turned that request and supplied filenames into the two messages Qwen received. No file contents or answer keys went to the classifier. The reply is the exact visible text. Use **Next incorrect list** for the nine misses. Toggle commentary independently. Download the complete public JSON from the page.

## Results

An exact match requires every new named file requested now in order and no others. Current uses the production reader. Literal uses the [fixed rule](../../../benchmarks/intent.py). B asks Qwen to choose from enumerated strings for each mention, with NONE and UNSURE available. We requested a JSON schema. The service accepted it. Enforcement is unknown.

| Method | Waterfront | Music | No new file | One | Two | All | Missing paths | Extra paths |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Current | 12/20 | 8/20 | 16/20 | 2/10 | 2/10 | 20/40 | 22 | 4 |
| Literal | 5/20 | 2/20 | 4/20 | 1/10 | 2/10 | 7/40 | 20 | 51 |
| B | 15/20 | 16/20 | 20/20 | 6/10 | 5/10 | 31/40 | 11 | 9 |

B gained 11 exact lists over current and 24 over literal without losing any exact lists. B failed both 18/20 author minima, the 36/40 overall minimum and the zero extra path rule. All replies parsed with no UNSURE, invalid, order-only or truncated replies. All 40 calls finished normally with no retries, missing calls, mechanical cases or preliminary pair. Ten empty-list requests offered no selectable paths. The other ten required declining available options.

Each cell below gives missing paths / extra paths.

| Method | Waterfront | Music | No new file | One | Two |
| --- | ---: | ---: | ---: | ---: | ---: |
| Current | 10 / 1 | 12 / 3 | 0 / 4 | 8 / 0 | 14 / 0 |
| Literal | 8 / 21 | 12 / 30 | 0 / 19 | 8 / 14 | 12 / 18 |
| B | 7 / 5 | 4 / 4 | 0 / 0 | 4 / 4 | 7 / 5 |

## Where the choices went wrong

The scanner offered 152 selectable spans across 85 mentions, including 41 supplied mentions with no choices. Only 20 out of 30 requested paths appeared among the choices. Every wholly representable list matched. Qwen picked 19 of the 20 available requested paths.

| Request | Missing from options | Qwen's extra selection |
| --- | --- | --- |
| a02 | tours/Shed map.md | Shed map.md |
| a04 | minutes/May recap.md | May recap.md |
| a06 | repairs/Loose grips.csv | Loose grips.csv |
| a09 | reports/By boat.csv and reports/By day.csv | By boat.csv and By day.csv |
| a18 | news/Oar drive.md | None. Qwen also missed the available Needs.csv that current intake found. |
| b02 | piano/What to bring.md | What to bring.md |
| b06 | Café Luna/load in.txt | load in.txt |
| b11 | tools/lesson totals.py | lesson totals.py |
| b15 | news/Open mic.md | Open mic.md |

The final token could include a slash. Up to three preceding words could not. In b06 the harness offered Café Luna/set.md and dropped the directory from the longer second path. Qwen selected a suffix instead of expressing uncertainty on eight requests. The unavailable paths explain why perfect lists were impossible there. They cannot establish how Qwen would respond to different options.

After grading, an offline check allowed slashes in those preceding words for non-supplied mentions. It found 173 raw spans including all 30 targets here, and 410 with all targets in the public set, the same count and coverage as before there. This compares original selectable options with exploratory strings before path validation. It does not test safety or model performance. No call was repeated and no score changed. Next, test explicit user decisions through existing clarification, then actual file delivery and restart. A suggested name alone cannot grant permission to write.

## Reproduce the analysis

Two fresh authors working separately saw only their brief and this instruction for their own letter, shown for a.

> Read and follow .benchmarks/names-by-role/independent1/a/brief.md. Your only inputs are this message and that brief. Follow the final reporting limit.

[Waterfront brief](a/brief.md), [requests](inputs/a.json), [key](a/key.json) · [Music brief](b/brief.md), [requests](inputs/b.json), [key](b/key.json). The two input files preserve the respective cases.json bytes. [Reader one](reader1.json) and [reader two](reader2.json) agreed with both keys on every list before seeing the answers. See [question hashes](../name-questions.json) and [other commitments](../name-keys.json). Two further independent graders inspected all calls and agreed on the scores. These are authored exercises with fixed proportions in two domains. They do not estimate performance on general user traffic.

One local model at build 71d7885, Ollama 0.40.25, qwen4:35b-a3b-dflash2-nvfp4, context 262144, temperature zero, reasoning none, nonstreaming, up to 192 generated tokens and 30 seconds per call, with a 1,800-second overall limit. We alternated the leading author by ordinal, starting with a01, b01, b02, a02. Prior prompts could affect caching. The first two calls reported no cache, 32 reported 265 cached tokens and six reported 266. No private reasoning text appears in the export.

| Author | Calls | Input | Of which cached | Generated | Sum of call seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Waterfront | 20 | 7,560 | 5,037 | 321 | 10.875 |
| Music | 20 | 7,776 | 5,039 | 342 | 11.132 |
| Total | 40 | 15,336 | 10,076 | 663 | 22.007 |

Elapsed including setup was 32.682 seconds. Paid model cost was $0. The trial is closed. Run from the source root without a service.

```sh
python -m benchmarks.holdout_report
python -m unittest tests.test_name_holdout tests.test_holdout_report
python -c 'from benchmarks import holdout_report as h, name_report as n; print(h.coverage(n.record()))'
```

The replay checks public commitments, reconstructs the messages and scores, checks request hashes, verifies ordered receipts and matches the exported record digest. The original clean run also checked the private raw exchanges. Private transport envelopes, local paths and service snapshots stay outside the repository. Public replay cannot independently authenticate a service or recreate its timings.

* Frozen manifest SHA-256 `1c991f1006a07546b0b1f60069ecb0f208ac815acdb1798e29029a84a81ed917`
* Closing receipt SHA-256 `ef20b07e1e2e4d538d74538d5cac178dd349fea9e31d787cbb8792fa194729c0`
* Canonical public JSON SHA-256 `27d49d674deb0740021580a5aac162a057e5629b76b2b8e305c62ca0a3cf1a13`
