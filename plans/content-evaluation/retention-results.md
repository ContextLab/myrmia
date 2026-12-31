# Which parts of an answer survive?

**The short reader kept many details. It still lost an important connection.** In [the Oz comparison](http://127.0.0.1:47878/#parts/b3), both Myrmia writers got the scene where the Magic Picture was gone. Neither got the later passage showing it working in the other story. Both missed that part of the explanation. Two of three whole-input answers passed it.

[Review each part on this Mac](http://127.0.0.1:47878/#parts/h2) · [Plan](retention.md) · [Votes](retention-results.csv) · [Comparisons](retention-pairs.csv)

## Compare against a repeat

We revisited twelve requests after both experiments had closed. The two earlier whole-input attempts both got **14 of 37 parts** right. What happens to those same 14 parts in a third whole attempt and in each Myrmia attempt?

| Attempt | Kept | Lost | Also passed outside the 14 | Total |
|---|---:|---:|---:|---:|
| Third whole, W | 12 | 2 | 6 | 18 |
| Earlier Myrmia, B | 12 | 2 | 10 | 22 |
| Later Myrmia, O | 14 | 0 | 8 | 22 |

Six of the 14 were paper questions and their support. Every attempt got those six. The two earlier whole attempts passed 19 and 21 parts in all. If we exclude both requests where any of the five writers needed a cap over 1,024 tokens, 30 parts remain and all 14 shared successes remain. The five totals in U, V, W, B, O order become 16, 21, 17, 20 and 20.

| Parts passed | U | V | W | B | O |
|---|---:|---:|---:|---:|---:|
| Books, 8 | 3 | 4 | 3 | 4 | 4 |
| Code, 11 | 5 | 6 | 5 | 7 | 6 |
| History, 12 | 5 | 5 | 4 | 5 | 6 |
| Papers, 6 | 6 | 6 | 6 | 6 | 6 |

All three whole attempts passed 12 parts in common. Both short attempts kept ten and the later one kept the other two. **No part met the plan's strict test for a repeated loss against all three whole attempts.** The reverse comparison matters too. Against W alone, B lost four and gained eight. O lost two and gained six. Against a majority of the three whole attempts, B lost four and gained six. O lost two and gained four. The totals conceal different mistakes. The score on complete user requests remains [as originally graded](deeper-results.md).

## What reached the writer?

- [The cover caption](http://127.0.0.1:47878/#parts/h2) accounted for both earlier short losses against all three whole attempts. The [earlier writer](http://127.0.0.1:47876/#call/406) did not receive the file name and invented one. It also missed the green gap separating the mines, despite receiving that evidence. The [later writer](http://127.0.0.1:47878/#call/245) received the name and passed both parts. All five attempts got the pages wrong.
- [The Magic Picture](http://127.0.0.1:47878/#parts/b3) accounted for both later short losses against W. The readers split on the overall contrast in each short answer. Both rejected the part about following the travelers. The second story was in the original oversized message and reached the [earlier](http://127.0.0.1:47876/#call/539) and [later](http://127.0.0.1:47878/#call/336) readers. The [earlier](http://127.0.0.1:47876/#call/542) and [later](http://127.0.0.1:47878/#call/339) writers got the uncertainty about undoing the magic, without the passage about watching the travelers. Both input reviewers agreed for each writer.
- [The process queue](http://127.0.0.1:47878/#parts/c2) shows why a high answer score can overstate what was delivered. Both short writers correctly explained the difference between threads and processes. Both input reviewers found that neither had the direct thread queue storage path. A model can know something that its excerpts do not demonstrate.
- [The parser](http://127.0.0.1:47878/#parts/c3) had no earlier short answer after the output limit. All four parts count as missing. We draw no conclusion about how that writer used the evidence.

On each short attempt the independent input readers agreed the request survived for all 37 parts. They found enough supporting material for 29, insufficient material for six and disagreed on two. B passed 21 of its 29 supported parts, O passed 18. B passed one of its six parts with insufficient evidence, O passed two. An answer failure with evidence present cannot by itself distinguish a weakness in presentation, inference, or the review.

Across U, V, W, B and O respectively, the answer readers disagreed on 4, 3, 1, 2 and 2 part grades. Both marked a contradiction on 11, 13, 16, 8 and 11 parts respectively. A contradiction on one part can coexist with correct information elsewhere.

## Read one row

[Open the review by part](http://127.0.0.1:47878/#parts/h2) or [inspect all grades](retention-results.csv). B1–B3 cover books, C1–C3 code, H1–H3 history and P1–P3 pasted research papers. The third book request was also a paste. A part is one requirement from the original question author. Some parts require several linked facts. For each paper we counted the answer and its support separately. The preview of each part belongs to the retrospective review only.

| Column | Recording | Window |
|---|---|---:|
| U, V | Two earlier whole attempts | 131,072 |
| W | Later whole attempt | 131,072 |
| B | Earlier ordinary Myrmia | 4,096 |
| O | Later ordinary Myrmia | 4,096 |

Each comparison starts from the original request and the same ordered source bytes. U, V and W sent identical initial writing requests per case, including settings. B and O both ran all stages from scratch. They sent different writer messages on eleven requests. P1 sent the same message twice. All five used the same local Qwen. The recorded calls include retries on length, starting at 512 output tokens. The CSV gives the last writer call number and its cap. The earlier call numbers open in [Reading in Pairs](http://127.0.0.1:47876/#summary) and the later ones in [Reading smaller pieces](http://127.0.0.1:47878/#summary).

- Two fresh AI reviewers per request saw the originals, question, reference and shuffled unique replies. P means passed, M incomplete, X contradicted and U unclear. PP is a pass. A missing reply counts as incomplete throughout. Both duplicate and conflicting statements were considered. Earlier all-or-nothing grades remain unchanged.
- After locking those grades, two different readers per ordinary writer input saw the requirements and that input alone. They checked the request and supporting evidence separately. Y means sufficient, N missing and U unclear. YY requires two affirmative judgments. Both readers must quote the text for each yes. In this study request quotes must occur in user messages. Evidence quotes must occur in a delivered file or user message. A match only in an earlier assistant reply is ineligible. These are evidence rules for the comparison. Myrmia still stores and can consult every earlier reply.
- The [location checks](report/delivered.py) reopen the exact shown ranges and request slices, including byte positions for repeated text. The review shows each matching position measured from zero. A literal match establishes where the words appeared. The reviewers judged whether they support the conclusion.

[Paired counts](retention-pairs.csv) give each comparison overall and per family. UV requires both earlier whole attempts to pass. UVW requires two out of three. W stands alone. Loss means only the comparison control passed. Gain means only the named method passed. Both and neither complete the counts. Capped rows exclude a request when any participating writing path requested more than 1,024 tokens. An empty eligible set would mean no comparison. Excluded parts stay in the file. Rebuild the table without recordings using the [counting script](report/retention.py).

These are 37 related requirements in twelve development cases. Some answers were identical across attempts. Repeated calls are measurements on the same materials. Neither these observations nor the earlier equal totals establish parity on fresh inputs.
