# Family Photo Day

Can Qwen turn a packet of changing instructions into a usable handoff? The [volunteer request](prompt.txt) and [18 dated records](paper.txt) came from an independent author. This is a new development example. The [grading key](key.md) and [protocol](plan.md) were reviewed before the run. Neither goes into a model prompt.

## Follow the request

Open `.benchmarks/photo-day/walkthrough.html` locally after replay. Select a route, then start with the original request. **Inputs** shows the actual messages, source and available operations. **Response** shows what the model returned. **Changes** separates actions affecting shared storage, other nodes, artifacts, records and other activity before the next call. Use **What happened next** to continue. The final screen shows what reached the caller. Only closed, verified assignments appear. The private recording stays out of the published package.

## Check the comparison

A is an ordinary Myrmia request, D sends the prompt and packet directly, and P shares spare calls among agents. Both Myrmia requests use the public client with automatic planning. The only model is local Qwen4 35B. Direct input framing and deadlines differ, calls run in a fixed order and repeated text may be cached. This one example cannot establish a general benefit.

From the repository root with Python 3.12, run these offline checks.

```sh
python -m unittest tests.test_photo_day tests.test_festival tests.test_planner_inputs
```

The following commands require the private recordings. The browser check also requires Playwright and Chromium. Report rebuilds the walkthrough if at least one route closed and verifies the copy used for independent reviews. Score also checks the published reviews against that copy.

```sh
python -m benchmarks.long_papers.photo_day report
python -m benchmarks.long_papers.photo_day score
python -m tests.capacity_browser photo-day
```

Two independent reviewers assess each distinct eligible answer without seeing the route. Each review file records `packet`, the SHA-256 of the exact blind packet, and `decisions`, keyed by SHA-256 of the answer text. Each entry includes `items` in key order, `citations`, `usability`, an `unsupported` list and a reason in `why`. The scorer requires two perfect scores with no unsupported claims. An ineligible reply fails. An interrupted or unstarted route stays outside scoring. With no eligible answers there are no reviews.

Collection uses `python -m benchmarks.long_papers.photo_day run` once at the frozen revision on the [isolated worker](../isolated-worker/README.md). It requires a clean checkout, a matching product tree and an unused study directory. Preserve any existing attempt, even on failure. Replaying the same observations makes no model calls.
