# Step through your own submission

## Why

The user wants to follow each real model call, see its prompt, files and tools, read its reply, inspect effects and click through what happened next. The [published reader](focus.md) does that one section at a time. The local board still puts all three sections on one screen. On the first call of the scripted document-format case, Chromium at 390 × 810 placed the response heading at y=832 and changes at y=1014. At 1280 × 810 changes started at y=748 behind the sticky navigation. Next went to call 2 from both. The test used the board against a disposable local copy with no inference.

## Changes to test

* Start with the original request. Default to one full-width section at a time. On every call screen keep the call number, role, model, task and worker visible. Preserve unknown and mismatched identities. Use Inputs → Response → Changes, then the next recorded send's Inputs or Outcome. Label Next with its destination. Back reverses that path. Include buttons for the three sections, a call selector, and an Overview switch for the whole call. Keep the current position on return from records. Handle no sends, wrap to start, keyboard focus, narrow screens and long text.
* In Inputs show the recorded files, tool definitions, text command evidence and limits on interpreting access before the open, verbatim messages including non-text fields. Separate the inventory from evidence actually present in messages. Keep the raw request accessible. Show public content and requested tool arguments on Response. On Changes show receipts, shared storage, nodes, artifacts, record and resource activity, local rejections, controller actions and next send. Keep uncertain associations, cancellations, withheld replies, incomplete snapshots and overlapping calls labeled. Preserve existing Overview checks and content.
* Use only the loaded snapshot and existing renderers. Keep changes within the board entry function and scoped styles. The prefix of walkthrough.js also generates old reports. Preserve those reports, the published reader and the call matching rules. Do not submit a prompt, change allocation or introduce a service request while browsing.
* In offline Chromium compare messages, model, public replies, tool arguments, receipts and change categories with actual records or Overview at 390 and 1280. Test keyboard and pointer navigation, records and downloads, no sends, stops, rejections and withheld replies. Check layout, inspect screenshots and record observations. Run the existing board and project checks, published reader checks, package builds and documentation checks. Update the board documentation and handoff. Review plan and implementation in successive fresh rounds, resolving issues before moving on.

## First review

The snapshot tree cannot establish which children Myrmia assigned in a particular interval. Show recorded assignment titles, including those before the first send, beside the relevant controller activity. Label the interval and distinguish this evidence from receipts linked by call ID. Check actual names, a shared note, a tool request and a write receipt against the events, including overlapping activity. Test the distinction on the focused screens. Do not infer that assignment implies execution.

## What changed

The second plan review passed. The board now starts at **Original request**. Each **Next** steps through **Inputs**, **Response** and **Changes**. Each call section is full width with the same model and node details. **Go to exact prompt** focuses the first open transcript entry. The section buttons skip directly to a part of the same call. **Overview** shows the entire call. The menu jumps by call. The return button keeps the current position.

Assignment titles and shared notes appear with event numbers and an explicit warning about timing. Linked receipts still use the original matching rules. A canceled or ambiguous request is flagged alongside model identity. A summary rejection appears under Changes. The shared renderer used for older reports is unchanged.

## Browser checks

Run `python -m tests.walkthrough_browser` and `python -m tests.project_browser` with Playwright and Chromium. Both use temporary data and scripted replies. The tests cover 390 and 1280 pixel widths, the full transcript, tool arguments and receipts, format and command failures, shared notes, assignments, ambiguous and withheld replies, overlap, skipped calls, controls, reconnects, draft preservation and downloads. The release examples remain under [the separate reader](focus.md).

For an additional offline check, the collection machine served a copy of the [five-call recording](../isolated-worker/README.md#what-the-caller-got) to a disposable board through the browser test fixture. At both widths, the inputs and replies matched the saved trace, call 4 showed the rejected command, call 5 showed the requested note with 37 and Outcome showed the failure. This replay made no further model calls. It did not publish the note or repair the run.
