# Did Qwen identify the files users wanted?

**Independent result** · [Qwen matched 31/40 new requests](../name-independent/README.md). Ten requested paths were unavailable and nine unrequested suffixes were selected. [Inspect all 40 calls](../name-independent/walkthrough.html). Keep the classifier disabled. Next, test explicit caller decisions and actual delivery and restart.

**Yes on 92 of 94 public requests when we requested a structured response.** Current intake got 51 right. The new method identified all 38 requests that authorized no new output and proposed no extra paths. It missed a file on two other requests. It qualified for a [fresh independent test](../name-holdout.md). No change to normal submissions. This measures file selection alone. No writer ran.

[Explore every request, decision and error](walkthrough.html) · [Protocol](../names-by-role.md) · [Code](../../../benchmarks/name_roles.py) · [Earlier classifier](../intent/README.md)

Download the HTML and open it locally. Start with the original request, switch A or B, or use **Next model error** to visit all five incorrect decisions. The message called “user” in the classifier contains a JSON object the harness assembled with the untouched task string, attached filenames and choices. The key appears separately after the model reply. The downloadable JSON includes original questions, fields and offsets, messages, request bodies, replies, usage, timings and scores. Optional commentary is separate. No private reasoning field was present. The explanation in one invalid answer is visible response text from Qwen.

## What changed

The previous classifier sometimes answered the embedded question. Here the harness presented each occurrence of a filename as a separate decision. It offered literal spans ending there, including possible longer names with spaces. It blocked names conflicting with supplied sources. The model could choose an offered path, NONE or UNSURE. We sent the same system and user messages twice. A requested JSON through instructions alone. B also requested a schema with the fields and their permitted strings. The service accepted the request. These observations cannot show whether or how it enforced the schema.

The scanner saw 196 mentions in the scored requests. Of these, 78 corresponded to supplied names with no selectable path. After filtering, there were 410 selectable alternatives across occurrences. The [initial count](../names-by-role.md) deduplicated within a request and excluded only literal matches to source names. The model had no file contents beyond text the user provided inline. The parser accepted only complete decisions with exact fields, paths and membership, then checked the entire ordered set. The harness never repaired replies.

## Results and tradeoffs

The [first 70 requests](../reconciliation/README.md) combine 36 development, ten control and 24 previously published direction requests. The [next 24](../reconciliation/cases.json) came from a later study. All were public during design. All columns below count whole requests except the two path counts.

| Method | First 70 | Next 24 | No new file / 38 | One / 27 | Two / 29 | Missing paths | Extra paths |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Current intake | 41 | 10 | 33 | 9 | 9 | 47 | 5 |
| Literal names except inputs | 49 | 13 | 19 | 17 | 26 | 3 | 34 |
| A · Prompt only | 67 | 24 | 36 | 27 | 28 | 1 | 0 |
| B · Schema requested | 68 | 24 | 38 | 26 | 28 | 2 | 0 |

The next table counts missing / extra paths. Each request belongs to one source group and one output-count group. Every partial match occurred in a two-file request from the first group. No method returned a complete set in the wrong order.

| Method | First 70 | Next 24 | None | One | Two |
| --- | ---: | ---: | ---: | ---: | ---: |
| Current | 37 / 0 | 10 / 5 | 0 / 5 | 18 / 0 | 29 / 0 |
| Literal | 0 / 23 | 3 / 11 | 0 / 22 | 3 / 9 | 0 / 3 |
| A | 1 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 1 / 0 |
| B | 2 / 0 | 0 / 0 | 0 / 0 | 1 / 0 | 1 / 0 |

One case, dev32, contained no recognized filename. Each method got it right with zero calls. Among the 93 actual classification replies in each condition, A got 90 right and B got 91. Both rejected the five earlier false assignments on r03, r06, r16, r18 and r20. Neither method abstained or returned the right names in the wrong order. The production reader had 11 partial matches. Each Qwen method had one. A's two invalid replies count as failures even though both included the right negative decision inside other text.

| Method | First 70 wins / losses vs current | Next 24 vs current | First 70 vs literal | Next 24 vs literal |
| --- | ---: | ---: | ---: | ---: |
| A | 28 / 2 | 14 / 0 | 20 / 2 | 11 / 0 |
| B | 27 / 0 | 14 / 0 | 20 / 1 | 11 / 0 |

The net difference between B and A is one request. B improved the two format failures and lost one correct file decision. Only B met the predeclared rules. The two conditions share most of their design. This gives no clean estimate of how much the revised prompt, candidate enumeration or schema alone helped over the earlier study.

## Every model error

* **dev14, both.** The request opened with “Make brief.md a summary” and later explicitly named talking-points.txt. Both conditions chose only the second file. The current reader kept only brief.md. B lost a correctly identified individual path even though it preserved all previously correct whole lists.
* **dev24, A.** The model correctly treated purchases.csv as an input but fenced its JSON in Markdown. Invalid reply.
* **prior09, A.** Qwen explained why the user wanted advice and added fenced JSON. Invalid reply.
* **prior17, B.** The user wanted a list in restock.tsv and prohibited a full catalog.csv. B declined both. A recovered the correct file.

Two fresh graders independently checked all 188 calls and 376 method scores against the original prompts and frozen key. They found no discrepancy. Setup included one empty model preload, separate from the 188 classification calls. The preliminary pair was unscored. Both replies excluded the handbook example and selected Packing Notes.md.

## Time, calls and cost

We ran Qwen4 35B locally through Ollama 0.40.25 at commit `b1c2335`. The model tag, digest, ordered payloads and settings are in the download. Temperature was zero, the requested reasoning level was none and the combined output limit was 192 per call. Every reply reported stop. There were no unverified sends. Neither hidden reasoning nor a separate reasoning count was reported. All model charges were $0.

| Calls | Number | Input including cached | Cached | Generated | Seconds in calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| A scored | 93 | 35,110 | 29,153 | 1,680 | 36.136 |
| B scored | 93 | 35,110 | 30,016 | 1,517 | 32.629 |
| Preliminary pair | 2 | 738 | 365 | 34 | 3.492 |
| Total | 188 | 70,958 | 59,534 | 3,231 | 72.257 |

Overall elapsed time was 93.36 seconds including setup and checks. After the preliminary pair, A ran first 47 times and B first 46 times. Every second call reused all but four input tokens. The order and cache affect time, so the table does not establish a speed advantage. A production decision would use one of 16 calls, leaving 15 for the rest of that request. The two baseline readers used no model calls. A future comparison must count the extra call and protect necessary reads, writing and review.

## Recheck the record

Run `python3 -m benchmarks.name_report` offline in the checkout or unpacked source distribution. It reconstructs assignments, compares field spans, messages and schemas, checks usage, and rescores all four methods against the original public keys. For private verification, use a clean checkout at `b1c2335` with the frozen Python 3.12.11 interpreter. Pass the original capture directory to `python3 -m benchmarks.name_trial grade DIRECTORY`. That read-only command validates all 947 sealed files and checks the service before and after every call. Keep the original 948 files including the completion record private. The public export omits machine paths, service snapshots and raw envelopes. It cannot independently prove the origin of model traffic. No new service calls or retries are needed.
