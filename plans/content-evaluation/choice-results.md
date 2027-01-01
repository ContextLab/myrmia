# Could Qwen pick the better answer?

**It missed the target.** Choosing among existing replies earned 62.5% of required points. Keeping the first answer earned 63.75%. Both solved six of twenty requests completely. Of the fifteen requests with replies that earned different numbers of points, Qwen picked a top answer seven times. Choosing uniformly among the finished answers would give 7.33 on average. We kept the ordinary reader.

[Step through 82 comparisons](http://127.0.0.1:47883/#summary) · [Plan](choose-answer.md) · [Every ballot](choice-ballots.csv) · [Field order](choice-fields.csv) · [Earlier votes](keep-votes.csv) · [What a perfect choice could recover](complement-results.md)

## Two unanimous decisions

[The right sound](http://127.0.0.1:47883/#call/4). Three replies predicted the sound of Viv’s lane rope in Baths. Two of those replies also said the brass button follows the story on air, which was Kit’s bakery. Qwen spotted that contradiction. All four votes picked Kit’s scraper. The answer still restarted in the middle of the numbered passage.

[The rejected numbers](http://127.0.0.1:47883/#call/13). Two replies reported 180,221 matches out of 231,162. The paper confirms the counts in E231. The shortened request ended with two figure captions. Qwen rejected the numbers because it could not see the supporting paragraphs. All four votes favored an answer that called the question unanswerable from the excerpts.

The two examples show why an internally consistent answer can still need checking against the original. In [the rowing comparison](http://127.0.0.1:47883/#call/30), Qwen even endorsed the wrong explanation for a fast-moving boat. No ordinary candidate got the Blue Pearl point. Selecting a reply cannot fill the [eight requirements all four missed](complement-results.md#what-no-choice-could-fix).

## What ran

We reused the [four ordinary answers](keep-writing-results.md). B and O are earlier readings. A and C are repeats of their writing step. Qwen saw the goal both readers recovered and the numbered replies. It had no additional tools, passages, reviews or grades. The letters were invisible. Every answer occupied every position equally often. We recorded the most popular answer unchanged. A tie kept B. C5-C never finished, so C5 used all six orders of its three available replies. The other requests each had four orders.

All 82 calls closed and replayed. They used 132,690 input and 12,170 output tokens. The 79 votes and three explicit abstentions all put the explanation first. There were no invalid replies or cutoffs. Seven decisions were unanimous. Twelve others had a unique winner and C5 tied. There was no all-abstain fallback. No vote saw an earlier vote. The model, prompt, source links, candidate order, exact reply, recorded decision and later inspections are in the [viewer](http://127.0.0.1:47883/#summary).

| Answers available | First | Second | Third | Fourth | Abstained | Invalid | Cut off |
|---|---:|---:|---:|---:|---:|---:|---:|
| Four | 20 | 13 | 17 | 23 | 3 | 0 | 0 |
| Three | 4 | 2 | 0 | — | 0 | 0 | 0 |

Position and length may affect preferences. The votes are repeated decisions on the same inputs. They cannot establish a position preference in general. Qwen kept the longest answer six times and the shortest five times.

## Scores

Every request has equal weight. For each answer, count the fraction of required parts that both blind reviewers passed. Complete success includes presentation. Substantive success allows only presentation errors. Columns give percentages. The final three columns drop all of C5. No other request is excluded. B and the four-answer mean are the planned primary comparisons.

| Method | Parts | Complete | Substance | Parts without C5 | Complete without C5 | Substance without C5 |
|---|---:|---:|---:|---:|---:|---:|
| Qwen choice | 62.50 | 30 | 30 | 64.04 | 31.58 | 31.58 |
| B | 63.75 | 30 | 30 | 65.35 | 31.58 | 31.58 |
| O | 63.75 | 20 | 25 | 63.60 | 21.05 | 26.32 |
| A | 72.92 | 30 | 35 | 71.49 | 31.58 | 36.84 |
| C | 62.08 | 25 | 30 | 65.35 | 26.32 | 31.58 |
| Mean including missing | 65.63 | 26.25 | 30 | 66.45 | 27.63 | 31.58 |
| Uniform among finished | 66.46 | 26.25 | 30 | 66.45 | 27.63 | 31.58 |
| Shortest | 59.58 | 25 | 25 | 60.96 | 26.32 | 26.32 |
| Longest | 71.25 | 30 | 35 | 69.74 | 31.58 | 36.84 |

The chooser missed both primary targets and the length comparison with and without C5. The strong performance of A is retrospective. Removing C5 leaves seven top choices in fourteen opportunities against seven expected under uniform choice. The earlier whole-input scores used a separate grading round. This experiment cannot show parity.

## Decisions by request

An asterisk means abstention. Best and chance refer to the largest number of passed parts among available answers, including ties for best. A dot indicates equal counts on every answer.

| Request | Votes | Kept | Best | Chance |
|---|---|---|---|---|
| P1 | C×1 O×3 | O | no | 1/2 |
| B1 | A×2 O×1 C×1 | A | no | 1/4 |
| C1 | B×2 A×1 C×1 | B | no | 1/4 |
| H1 | A×4 | A | yes | 1/2 |
| P2 | B×4 | B | · | · |
| B2 | B×4 | B | no | 1/4 |
| C2 | A×4 | A | yes | 3/4 |
| H2 | B×3 C×1 | B | yes | 3/4 |
| P3 | A×1 ∗×1 C×2 | C | yes | 3/4 |
| B3 | A×1 O×2 B×1 | O | yes | 1/4 |
| C3 | A×4 | A | · | · |
| H3 | O×2 ∗×1 B×1 | O | yes | 1/2 |
| P4 | O×4 | O | no | 1/2 |
| B4 | A×3 B×1 | A | · | · |
| C4 | C×3 B×1 | C | · | · |
| H4 | O×3 C×1 | O | · | · |
| P5 | C×4 | C | yes | 3/4 |
| B5 | C×3 A×1 | C | no | 1/2 |
| C5 | B×3 O×3 | B | no | 1/3 |
| H5 | B×2 ∗×1 O×1 | B | no | 1/2 |

## Did the explanations identify real gains?

Two fresh reviewers independently examined each of nine requests that gained or lost credit relative to B. The planned rule required a common majority of the winning votes to identify the same real improvement. [H1](http://127.0.0.1:47883/#call/4) passed on the sound with four of four votes. [P3](http://127.0.0.1:47883/#call/49) passed on the answer with two of two. The selected reply avoided treating the total before exclusions as a known training count. Both reviewers credited [call 70](http://127.0.0.1:47883/#call/70) on B3 part 2, only one of two winning votes. Neither credited the other gained point or the explanations for P5. Two supported examples are insufficient given the overall losses.

The other five changes were losses. P1 introduced a wrong linguistic rule. B1 mistook Jack for the boy praised by Jack. B5 missed the Scarecrow’s plan and misstated the Lion’s role at the ditch. On H3, Qwen rewarded an extra fallback for late arrivals. It omitted the later cutoff. The graders split and the answer lost overall credit despite retaining all four required points. P4 lost both points and overall credit. The linked votes include both explanations of each decision.

## Check the evidence

Run `python3 -B choice_scores.py choice-ballots.csv` in this directory for [the calculation](choice_scores.py). Reply sizes are UTF-8 bytes in B O A C order, omitting C5-C. The [comparison code](choose_answer.py) contains the exact prompt, position orders, parser and decision rule. [Tests for ballots](test_choose_answer.py) and [tests for scoring](test_choice_scores.py) use simulated replies.

On the recording Mac, `Open Answer Decisions.command` in `.benchmarks/content-lab/relationships` opens the [viewer](report/ballots.py) and starts the earlier viewers if needed. The [browser test](report/check_ballots.py) compares all 82 calls, 322 answer appearances and links, twenty original requests and later inspections. It uses a temporary feedback store and simulated reply to a visitor question. Actual notes and later local questions stay separate from every experiment.
