# What did the extra reader time buy?

**One controlled request recovered.** A 700 ms fourth read used to time out. With a larger allowance the same scripted task reached the writer and reviewer, and delivered the requested count in eight calls. A 900 ms read still timed out. Whether the new limit would have saved the [interrupted QASPER attempt](../reader-capacity/results.md) is unknown. That assignment remains closed to further requests.

[Decision plan](plan.md) · [Timing data](timings.json) · [Original deadline study](../section-time.md) · [Implementation](../../../myrmia/resources.py)

## How the deadline changes

An isolated reader with an acquired single service slot can now receive up to half its estimated duration in additional time, previously one quarter. The extra still cannot exceed 1% of flexible time after measured work, timeout bounds and saving. The rule applies to measured sections with an estimate of at least 250 ms while some later work is unmeasured. Other readers, cold estimates, merges, planning, calling limits and hard deadlines keep their existing rules. The profile still prices measured work at the longest elapsed sample times 1.25, with its existing minimum. The forecast and actual extra seconds remain separate on the allowance record.

In the interrupted example, the estimate was 7.713 seconds. The earlier rule assigned 9.641 seconds. The new calculation would assign 11.569, leaving the other reader 123.508, each merge 87.914, the writer and reviewer 124.114 each and one second to save. The client never saw the ninth reply. Its 9.640 second timeout is a lower bound on the wait required. No extra calls are granted.

## What the saved timings establish

We checked five training series against their saved digests. The 32 closed Myrmia assignments contributed 85 complete answer timings in the same section size class. Six earlier answers from the interrupted assignment are excluded. We applied these same 85 durations to two decisions with relatively short limits. Both 3 ms and 15 ms dispatch loss gave the counts below. The longest measured dispatch loss on the 39 extended sends was 14.64 ms.

| Extra allowed, before the 1% cap | First decision | Durations fitting | Latest decision | Durations fitting |
| --- | ---: | ---: | ---: | ---: |
| None | 7.434 s | 77 | 7.713 s | 78 |
| 25% | 9.293 s | 83 | 9.641 s | 84 |
| 50% | 11.151 s | 85 | 11.569 s | 85 |
| 75% | 13.010 s | 85 | 13.227 s | 85 |
| 100% | 13.088 s | 85 | 13.227 s | 85 |

The longest of the 85 was 11.113 seconds. The 50% rule was the smallest tested increase that covered it at both decisions. These comparisons mix service histories and use the same timings that motivated the change. They stress the rule and cannot estimate future success.

We also restored the original floor, remaining time, save reserve, weights and dispatch loss of each extended send. Both 25% and 50% covered all 35 observed returns on closed assignments. Those comprised 23 ordinary answers, six cached turns, three tool turns and three incomplete replies. The interrupted assignment contributed three other observed returns that fit under either rule and one timeout of unknown duration. Fitting the service time does not imply a useful answer.

## Same task, different limits

The client submitted the same 55,800-byte synthetic file in each condition. The first three reads each slept 400 ms. Only the allowance rule and specified fourth-turn behavior varied. The client and controller ran with real clocks and a scripted transport. A test double stood in for the cross-process lease. Times below are the remaining fourth-call limits at the transport, rounded to milliseconds.

| Delay | Previous limit | New limit | Previous outcome | New outcome |
| --- | ---: | ---: | --- | --- |
| 450 ms | 640 | 767 | Delivered | Delivered |
| 700 ms | 637 | 769 | Timed out | Delivered |
| 900 ms | 641 | 769 | Timed out | Timed out |
| 450 ms listing | 641 | 768 | Delivered | Delivered |

The listing took one extra call and the reviewed result arrived on call nine. Timed-out runs had four sends, one missing reply, 12 unused calls and no held calls. Late returns left the recorded results unchanged.

## What later work can lose

When five readers used identical durations of 7, 9, 10, 10 and 12 seconds with a 600-second deadline, both rules left 551 seconds after saving. When each consumed its entire allowance, their observed durations and future estimates grew at different rates. With two equally weighted operations left, the earlier rule left 489.790 seconds and the revised rule left 455.993. A subsequent 235-second operation fits the earlier 244.895-second share and exceeds the revised 227.997-second share. This example compares different reader durations. An individual decision retains at least 99% of every flexible downstream share, with no cumulative guarantee.

With 100 seconds both full-use simulations left 35.718 seconds. With 55 seconds both stopped before the last read. The 1% cap already applied under both rules in these cases.

## Reproduce offline

Run these commands from the source checkout. Timing comparisons reject runs that miss the intended boundaries because of local scheduling.

```sh
python -m benchmarks.reader_deadlines
python -m benchmarks.reader_deadlines timed
python -m unittest tests.test_reader_deadlines tests.test_section_time tests.test_dispatch_room
python -m benchmarks.section_time
```

The last command uses the previous rule to reproduce the original study. On the collection computer, compare the public data with private inputs using `python -m benchmarks.reader_deadlines extract | cmp - plans/allocation/reader-deadlines/timings.json`. The digest of the partial capture comes from the previous diagnostic and does not certify service closure. No command calls a model.
