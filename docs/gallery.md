# Gallery

An app can look finished and still export the wrong file. We chose five projects with behavior you can check yourself, from a metro route that changes when a line closes to a sequencer that should go silent when you press Stop.

Each project starts with the same brief for two builds. **One call** gives a model one attempt. **Myrmia** gives the same model a plan written by the example authors, smaller assignments and chances to repair specific failures. A score counts browser checks passed for that project. Compare versions of the same app. Each app has different checks.

Switch versions, try the controls and open **Walkthrough** to see where a result changed. The separate **Planner** tab shows what the model chose on its own. Everything runs here without an account.

```{raw} html
<div id="gallery-viewer" aria-label="Interactive examples"></div>
```

## Read the experiment

**Planner** shows a separate experiment. Given just the original request, would the model split the work? Myrmia follows the list of functions to delegate. On two tasks that list contradicted the model’s explanation. An empty list means **One author** with browser review. An unusable plan triggers the same approach by **Fallback**.

**Compare** shows the actual builds. One received a single prompt. The team also received a plan, instructions for joining the pieces and feedback on failures. The comparison includes calls, tokens, screenshots, source and individual checks.

## Things to try

**Fault Lines** uses a frozen [USGS earthquake catalog](https://earthquake.usgs.gov/fdsnws/event/1/query?format=csv&starttime=2019-07-04T17:00:00&endtime=2019-07-12&minmagnitude=2.5&latitude=35.77&longitude=-117.6&maxradiuskm=60&orderby=time-asc) for the week of the 2019 Ridgecrest sequence. Both builds receive the same 2,061 records at runtime. At the very start of the timeline, check the first magnitude against the data. It’s **3.98**. With the full timeline and a minimum of 7.1, only event `ci38457511` should remain. Open the CSV and compare it with the display.

**Glasshouse** gives four workers the instrument panel, synthesis, oscilloscope and controls. Try changing the tempo from 120 to 60 while it’s playing. The playhead should take four seconds to cross the grid. At 120 BPM, the WAV should have 88,200 stereo frames. Clear the pattern and export again. The length should stay the same and the samples should be silent.

In these two examples, the first team assembly passed **fewer** checks than the direct answer. Open **Walkthrough** and select **First test** to see why. Each revision records what reviewers told the worker and what it returned. **Compare** puts the results side by side. You can enlarge a screenshot or try either version.

**Afterimage** turns a torus knot into a print. Move Phase, switch palettes, then try Next seed and Undo. Export a PNG and check that the saved print matches the preview. This is client-side drawing. The download comes from the embedded canvas.

**Meridian** models a seaside metro. Closing Coral forces a detour from Port through Market and Civic. Watch the transfer penalty change the route. Reverse the trip and inspect the JSON itinerary. Now close Amber as well. Port should be cut off.

**Oz Atlas** maps character mentions in [fourteen novels](editions.md). Switch from Dorothy to Ozma and select the final chapter. Read the highlighted passage. Search the excerpts for Kansas to follow a detail across the collection. Python prepared the chapter counts and source snippets for both pages. For the full text, select the source beneath a passage, then confirm the edition link in the gallery. An unsuccessful search keeps the prior chapter selected. Clear the search to browse again.

On small screens use **Expand** for more room to draw and explore the maps.

The gallery uses `Client.submit_plan`. The same local model wrote the page fragments and repairs, one assignment at a time. Python joins the fragments and supplies the catalog. The custom checks examine the finished page and exported bytes in Chromium. The example authors selected which findings to send back. This takes more calls and guidance than the direct prompt. To try the [built-in browser review](prompt.md#request-an-interactive-result) with a single prompt, use `ask`.

## Run the experiment

[Set up LM Studio](workers.md) and [install Chromium](checks.md#check-an-interactive-page) in a source checkout. Choose a model ID and a new output directory. Allow enough context for the brief and up to 16,000 output tokens for the direct response. Use a 32,768-token window to fit the brief and response.

```sh
python -m examples.gallery.studio atlas .benchmarks/my-atlas --model MODEL_ID
python -m examples.gallery.check atlas .benchmarks/my-atlas --versions solo team
python -m examples.gallery.compare .benchmarks/my-atlas solo team
```

For the instrument, use `sound` and a different directory. Inspect the screenshots, saved pages and `*.checks.json` reports. The comparison flags disappearing evidence, failed checks and lost passes. It does not grade design. Both candidates can be worth keeping.

### Run the print, transit and book examples

Use `print` for Afterimage and `rail` for Meridian. Start each project in its own directory.

```sh
python -m examples.gallery.workshop print .benchmarks/my-print --model MODEL_ID
python -m examples.gallery.workshop_checks print .benchmarks/my-print
python -m examples.gallery.compare .benchmarks/my-print solo team
```

The print check compares canvas pixels with the decoded PNG. The route check reads the JSON file after a closure and a reversal. Both use a sandboxed frame like the one in this documentation. For a separate audit of Meridian’s solver, run `python -m examples.gallery.routing .benchmarks/my-rail/team.html` after building `rail` there. It tests every ordered pair of stops across all 32 combinations of closed lines. A second algorithm computes the minimum elapsed time by considering whole rides plus transfers. The audit checks every leg, including zero-length trips, ties and disconnected stations.

The workshop runner validates module contracts and can retry missing work with `--resume`. The walkthroughs include additional reviewer requests after the browser checks. A fresh experiment will produce its own pages and may require different corrections. The task-specific checks are separate from the general-purpose browser reviewer.

To rebuild Oz Atlas, serve `qwen/qwen4-35b-a3b` in LM Studio. The command reads the bundled novels, prepares the shared index and records the planner response, each code fragment, both pages and the browser results. With all the responses saved, add `--replay` to run the checks again offline.

```sh
python -m examples.gallery.ozatlas .benchmarks/my-ozatlas
```

### Route a finding to its owner

If the count stays at zero, check the column mapping. Write `review.json` with one finding per affected module. Use your own observations if the failure differs.

```json
{
  "controls": "All 2,061 events disappear at the default threshold. Check each field against the prompt. The last field is a string ID. Verify the 7.1 boundary too."
}
```

```sh
python -m examples.gallery.revise atlas .benchmarks/my-atlas review.json --parent team --version revision --patch --model MODEL_ID
python -m examples.gallery.check atlas .benchmarks/my-atlas --versions revision
python -m examples.gallery.compare .benchmarks/my-atlas team revision
python -m examples.gallery.compare .benchmarks/my-atlas solo revision
```

Each replacement must match exactly once in the original module. Overlapping edits fail. Omit `--patch` for a whole module rewrite, using a fresh version name. The manifest records the parent hash, findings and origin of every module. Keep the directory private. It contains the original replies, generated code and run history.

## Try automatic planning

Could the model find a useful way to divide the work without a supplied plan? We chose Fault Lines and Glasshouse because each has a calculation you can test separately from the interface. We gave Myrmia just the brief and any required data. We held back the independent browser checks until the end so the model couldn’t use their answers.

**What happened with automatic planning?** Fault Lines delegated map projection and grouping events for the histogram. It passed 30 of 32 checks before review timed out. Glasshouse delegated WAV encoding and passed 29 of 30. Undo failed after editing one pad. Neither build passed Myrmia’s own review. Open **Planner** for the screenshots and reports. The 32/32 and 30/30 results under **Myrmia** use supplied plans and extra guidance.

**What changed with feedback?** In separate continuations, we gave the model specific findings from the independent browser checks. Glasshouse fixed single-pad Undo and reached 30/30. Fault Lines restored magnitude precision and reached 31/32, but filtering with the keyboard could leave a stale tooltip. Both runs still awaited internal verification. These scores include outside guidance.

To repeat the test, run the same briefs through [`Client.ask`](prompt.md#how-a-page-gets-built) using the same model. Start from a source checkout with LM Studio and Chromium installed as above. Choose a fresh directory for each run.

```sh
python -m examples.gallery.automatic atlas .benchmarks/auto-atlas --model MODEL_ID
python -m examples.gallery.automatic sound .benchmarks/auto-sound --model MODEL_ID
```

For the atlas the runner passes the catalog as `page_data={"eventsData": rows}`. The model sees the schema in the brief. It chooses what to delegate and suggests browser probes. The runner supplies no hand-written assignments or repair findings. It allows 16 calls and 20 minutes with one local worker.

Open `manifest.json` to see the proposed functions, calls, final status and each version’s verdict. Compare `v0.html` with subsequent versions and check the corresponding screenshots and `*.checks.json` files. The independent checks run **after** generation, so they cannot influence repairs. Look for controls that disappeared or stopped working. Compare the same behavior on the one-call page. A stopped test may produce only a few checks, so compare the labels and missing observations as well as the totals.

The command returns success only when Myrmia accepted the final page and it passed all independent checks. Keep the output folder private. It includes local run state and the event trace.

### Test what the screen and speakers actually produce

An earthquake plot can redraw after a drag and still collapse thousands of points into one thin line. A sequencer can move its playhead correctly and keep making sound after Stop. Run additional checks on the rendered point distribution and the actual Web Audio signal. Pass paths to the versions you want to inspect.

```sh
python -m examples.gallery.perception .benchmarks/measurements --atlas .benchmarks/auto-atlas/v0.html --sound .benchmarks/auto-sound/v0.html
```

## Read a comparison

These are individual examples. The gallery includes the model ID, task outputs and the observations behind each verdict. Open **Browser checks** to see which behaviors the tests covered. A passing check can still miss a problem with the layout or the quality of the sound. Model output varies across servers and runs. See [benchmarks](benchmark.md) for comparisons over many questions.
