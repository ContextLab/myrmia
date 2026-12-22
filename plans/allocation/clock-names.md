# Time expressions and recovery at phone width

Two [observations from the closed study](paired-return/results.md) can be corrected without changing a model prompt or any decision. Both opted-in volunteer requests stopped before planning. An operator also reported clipped IDs in the submission selector at phone width. The full submission ID was visible underneath. Run IDs and submission IDs identify different things. Both matter after a restart.

## Reproduce first

For a fresh offline request template, “Write out the new hours in hours.txt. The doors open at TIME on weekends.”, _prerequisites rejected all eleven dotted meridiem examples below, including both cases and a leading zero. It accepted all five other expressions. The unknown extension check isolates the final a.m or p.m and treats it as a file. The selection validator is independent. Run this from a checkout without a worker or credential.

```python
from types import SimpleNamespace
from myrmia.delivery_choice import _prerequisites

for time in ("8:35 a.m.", "nine AM", "6 p.m.", "7:30 P.M.", "8:15 AM",
             "11:52 A.M.", "10 pm", "12 p.m.", "10 a.m. sharp", "8:05 a.m.,",
             "11 a.m.", "08:35", "14:30", "9 p.m.", "04:40 p.m.", "7:03 p.m."):
    goal = f"Write out the new hours in hours.txt. The doors open at {time} on weekends."
    try:
        _prerequisites(SimpleNamespace(files=[], originals=[], request={"goal": goal}))
    except ValueError as error:
        print(time, error)
    else:
        print(time, "accepted")
```

## Intake

1. Ignore only the dotted a.m. or p.m. token in that one unsupported-extension check when immediately preceded by a valid one- or two-digit 12-hour time with an optional minute component (colon plus two valid digits, never a compact numeral), separated from the time by horizontal space. Require the terminal dot and a boundary. Avoid partial matching of a longer number, a filename component, path, decimal, invalid minute value or label on a new line. Preserve the submitted string and offsets exactly. No extension becomes a legal caller choice.
2. Keep direct references to missing or unsupported files, including a.m as a path, rejected. Exercise unsupported suffixes after a valid time, quoted and nested names, malformed and out-of-range times, missing named inputs and numeric path fragments. Do not relax the check on actual deliverables. Use new unrelated fixtures, including two files sharing a basename in separate directories. Keep all intake and review requirements, budgets, sole-worker settings and path validators in force. No changes to ordinary prompt interpretation or past grades.
3. Verify a public opted-in submission pauses with zero sends under scripted transport. Select exact paths once, drive the supported workflow to a reviewed publication, verify original wording and decision in all prompts, manifest paths and bytes after restart. Recheck all 16 probes. These are harness checks with scripted replies.

## Board

Preserve native selection, keyboard navigation and option values. Give options compact, distinguishable labels with a unique local list number and enough identifying information to navigate. Show both full identifiers for the selected submission in a wrapping, selectable readout adjacent to the selector even when details are closed. Keep a clear no-run state for failed and pending intake. Avoid stale values when changing selection, retain privacy language and include status and date. Keep exact values available on desktop and mobile.

Use separate loopback board processes and Chromium at 390 and 1280 pixels, keyboard changes between a linked run and an intake stop, full IDs and trace equality before and after, no clipped text or page overflow at either width, and real downloads of both equal basenames in separate folders. Retain the older approval checks. Update the public guides to describe the scope and where to find IDs. Run lint, targeted tests, packaging and documentation, replay the prior trial and use fresh implementation reviews until clean.

## Subsequent work

A real match still needs a separate live study. The remaining problems include automatic route selection, mixed note commands, and unparseable named-file verdicts. In the [older comparison](file-comparison/README.md) a clearer prompt still passed incorrect drafts. Plan an independent controlled test that holds the candidate fixed, includes wrong drafts and abstentions and accounts for every additional verifier call before proposing a change. Do not accept malformed reviews, add approval by default, infer consent or re-grade closed work.

### Dialog state

The current selector includes the whole localized date, identifier and status. Use the local ordinal plus the short ID suffix and status in the option. Put the full date, status and both IDs in the adjacent readout using textContent. The ordinal identifies an option only within the current list. Retrieve by the original submission ID. Clear the old trace synchronously when switching IDs so old downloads and actions are unavailable. Ignore errors and completions belonging to an earlier selection, including an A to B to A change. Test changing selection with details open, closing and changing with details closed, and a delayed failure from a previous selection. Keep the failure path for the selected request visible. Do not change the app's retry or delivery behavior.

### Ambiguity and baseline

Require the time to follow the separate word at or by, on the same line with ASCII spaces or tabs. Keep this exemption out of quotes and explicit filename operands. Reject “Read the file called 9 a.m.”, “Save the note as 9 a.m.” and “Save a.m.”, including quoted variants. Time-like words inside filenames are ambiguous. Prefer a conservative stop over permitting an unknown extension. Explain that writing a time as 08:35 avoids that ambiguity. The exemption can never authorize a new suffix.

In a separate Chromium probe on a missing attachment, the current option text measured about 599 pixels in a 312-pixel control at width 390 and 524 in a 404-pixel control at width 1280, even before padding and the arrow. Measure again after the change and check wrapping of both identifiers. The selected option, readout and trace must agree. Keep the board title and navigation unchanged.

Include the longest supported status (awaiting_delivery) with a multi-digit ordinal and ID suffix in the label measurement. The option must fit the available text width after padding and arrow allowance. A page-level overflow check alone cannot establish this.

The baseline rejected unquoted “Read the file called Shift at 9 a.m.” but admitted the spelling with the final dot inside quotes. The latter did not match the unsupported-extension token boundary. Add a targeted stop for such quoted time-like file operands. Check the preceding clause for explicit reading, naming and delivery language, even if words intervene before at or by. Use unrelated sentences for positive tests. Do not represent this as full natural-language disambiguation.

## Implementation results

All 16 time probes passed after the change. In a separate scripted prompt, “Return at 11 P.M.” still triggered the conservative delivery-verb guard. The [guide](../../docs/prompt.md#confirm-the-destinations-before-planning) documents that limitation. The positive integration case now uses “Depart at 11 P.M.” and “Arrive by 5:20 a.m.” and verifies the original complete wording in all four scripted calls. The 134 previously scored public strings had the same validation totals as before this change. No live study prompt was resubmitted.

The new stopped option measured about 148 pixels in the 312-pixel control and 129 in the 404-pixel control. The [browser check](../../tests/delivery_browser.py) exercises the longest status, keyboard changes with the details closed and open, stale success, stale failure, a current failure and exact trace and published bytes at each width. It uses a local scripted chat server. These checks establish intake and display behavior only.

Review also exposed a delayed decision completion that reloaded whichever submission was selected when the response arrived. In the browser timing fixture the new submission lost its unsent “Saturday” reply. The revised handler refreshes only its original selection. The fixture preserved the reply at both widths. These last timing probes intercept requests in the test browser. They make no real decision.

The general sentence splitter failed on numbered and lettered file lists, abbreviations such as Dr. and paths containing spaces. The final exception recognizes a short schedule clause beginning the request or immediately after a sentence ending with a supported suffix or dotted time. This intentionally misses some prose. The browser fixture also delays a failed load over a close and reopen of the same submission.
