"""Black-box checks for the two studio briefs. No access to candidate JS state."""

import csv
import io
import json
import math
import re
import sys
import wave
from array import array
from collections import Counter
from pathlib import Path


def _control(page, pattern):
    name = re.compile(pattern, re.I)
    for role in ("button", "link"):
        choices = page.get_by_role(role, name=name)
        if choices.count():
            return choices.first
    return page.get_by_text(name).first


def _number_control(page, key, label, minimum, maximum):
    """Use the requested ID first, then an accessible label or unique matching range."""
    fields = page.locator("input:is([type=range], [type=number]):visible")
    requested = fields.and_(page.locator("#" + key))
    if requested.count():
        return requested.first
    labeled = fields.and_(page.get_by_label(re.compile(label, re.I)))
    if labeled.count() == 1:
        return labeled.first
    matches = [el for el in fields.all() if el.evaluate("e=>[+e.min,+e.max]") == [minimum, maximum]]
    if len(matches) == 1:
        return matches[0]
    return None


def _set(field, value):
    if field is None:
        return
    field.fill(str(value))
    field.blur()
    field.page.wait_for_timeout(120)


def _download(page, extension):
    from playwright.sync_api import TimeoutError as DownloadTimeout

    try:
        with page.expect_download(timeout=3000) as pending:
            _control(page, f"export|download|{extension}").click()
        item = pending.value
        if not item.failure():
            return item.suggested_filename, item.path().read_bytes()
    except DownloadTimeout:
        pass
    # Missing or broken downloads fail the file checks without losing the UI checks.
    return None, b""


def _plots(page):
    # Prefer large rendered plots over inline icon glyphs, independent of DOM IDs.
    plots = []
    for item in page.locator("canvas:visible, svg:visible").all():
        box = item.bounding_box()
        if box and box["width"] >= 80 and box["height"] >= 30:
            plots.append((box["width"] * box["height"], item))
    return [item for area, item in sorted(plots, key=lambda pair: -pair[0])]


def _orbit(page, plot, ids, verify):
    plot.scroll_into_view_if_needed()
    box = plot.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    before = plot.screenshot()
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + box["width"] / 4, y + 10, steps=8)
    page.mouse.up()
    page.mouse.move(0, 0)
    page.wait_for_timeout(180)
    verify("Dragging changes the main plot", before != plot.screenshot())
    # Search the dense middle of the plot for an individual hover readout.
    body = page.locator("body")
    magnitude = page.locator("#mag")
    magnitude.focus()
    known = body.inner_text().casefold()
    for j in (0, 1, -1, 2, -2, 3, -3):
        for i in (0, 1, -1, 2, -2, 3, -3):
            page.mouse.move(x + box["width"] * i / 12, y + box["height"] * j / 10)
            text = body.inner_text().casefold()
            if any(key in text and key not in known for key in ids):
                verify("Hover reveals a catalog event ID", True)
                page.keyboard.press("End")
                page.wait_for_timeout(150)
                empty = body.inner_text().casefold()
                verify(
                    "Keyboard filtering dismisses a hovered event",
                    magnitude.input_value() == "7.5" and not any(key in empty for key in ids),
                )
                page.mouse.move(0, 0)
                _set(magnitude, 2.5)
                return
    verify("Hover reveals a catalog event ID", False)
    verify("Keyboard filtering dismisses a hovered event", False)
    page.mouse.move(0, 0)


def atlas(page, verify):
    catalog = json.loads((Path(__file__).parents[1] / "data/ridgecrest.json").read_text())
    start, end = catalog[0][0], catalog[-1][0]
    timeline = page.locator("#time")
    magnitude = page.locator("#mag")
    count = page.locator("#count")
    plots = _plots(page)

    def filtered(percent, minimum):
        cutoff = start + (end - start) * percent / 100
        return [row for row in catalog if row[0] <= cutoff and row[4] >= minimum]

    def check(percent, minimum, *, download=False):
        target = filtered(percent, minimum)
        case = f"{percent}% · M ≥ {minimum}"
        shown = re.search(r"\d+", re.sub(r"(?<=\d)[,\s](?=\d{3}\b)", "", count.inner_text()))
        verify(
            f"{case} · {len(target)} visible",
            count.is_visible() and shown and int(shown[0]) == len(target),
        )
        text = page.locator("body").inner_text().casefold()
        if target:
            *_, mag, key = max(target, key=lambda row: row[4])
            magnitude_text = re.escape(str(mag))
            verify(
                f"{case} · strongest {key} M{mag}",
                key in text and re.search(rf"(?<!\d){magnitude_text}0*(?!\d)", text),
            )
        else:
            verify(
                "No stale event or invalid number in empty view",
                not re.search(r"\b(nan|infinity|undefined)\b", text)
                and not any(row[-1] in text for row in catalog),
            )
        if not download:
            return
        name, data = _download(page, "csv")
        rows = csv.reader(io.StringIO(data.decode("utf-8-sig", errors="replace")))
        header = next(rows, None)
        verify(
            f"{case} · ridgecrest.csv with exact header",
            name == "ridgecrest.csv"
            and header == ["time", "latitude", "longitude", "depth", "mag", "id"],
        )
        # Numeric formatting and sort order are unspecified. Preserve duplicate multiplicity.
        try:
            actual = Counter(
                (int(t), float(lat), float(lon), float(depth), float(m), key)
                for t, lat, lon, depth, m, key in rows
            )
        except ValueError:
            actual = None
        verify(
            f"{case} · exact CSV records", bool(header) and actual == Counter(map(tuple, target))
        )

    verify(
        "Time and magnitude slider bounds, step and defaults",
        timeline.evaluate("e=>e.type==='range' && +e.min===0 && +e.max===100 && +e.value===100")
        and magnitude.evaluate(
            "e=>e.type==='range' && +e.min===2.5 && +e.max===7.5 && +e.step===0.1 && +e.value===2.5"
        ),
    )
    check(100, 2.5, download=True)
    if plots:
        _orbit(page, plots[0], [row[-1] for row in catalog], verify)
    before = [plot.screenshot() for plot in plots]
    _set(timeline, 10)
    check(10, 2.5)
    _set(magnitude, 3.6)
    check(10, 3.6, download=True)
    verify(
        "Three linked plots redraw after filtering",
        sum(plot.screenshot() != image for plot, image in zip(plots, before)) >= 3,
    )
    _set(magnitude, 7.5)
    check(10, 7.5, download=True)
    _set(magnitude, 2.5)
    _set(timeline, 0)
    check(0, 2.5)
    _control(page, "play").click()
    page.wait_for_timeout(550)
    _control(page, "pause").click()
    paused = float(timeline.input_value())
    page.wait_for_timeout(350)
    verify(
        "Play advances and Pause holds time",
        0 < paused < 100 and float(timeline.input_value()) == paused,
    )
    _set(magnitude, 4)
    _control(page, "play").click()
    page.wait_for_timeout(220)
    _control(page, "reset").click()
    page.wait_for_timeout(400)
    verify(
        "Reset restores filters and stops playback",
        float(timeline.input_value()) == 100
        and float(magnitude.input_value()) == 2.5
        and _control(page, "play").is_visible(),
    )
    check(100, 2.5)
    viewport = page.viewport_size
    page.set_viewport_size({"width": 360, "height": 765})
    _set(magnitude, 7.1)
    check(100, 7.1, download=True)
    verify(
        "Phone sliders and count fit within screen",
        all(
            e.evaluate(
                "e=>{const b=e.getBoundingClientRect();return b.width>0 && b.left>=-1 && b.right<=innerWidth+1}"
            )
            for e in (timeline, magnitude, count)
        ),
    )
    page.set_viewport_size(viewport)


def _mix(page, verify, label, bpm):
    name, data = _download(page, "wav")
    expected = round(44100 * 240 / bpm)
    try:
        with wave.open(io.BytesIO(data)) as audio:
            frames = audio.readframes(audio.getnframes())
            valid = (
                name == "glasshouse.wav"
                and audio.getparams()[:5] == (2, 2, 44100, expected, "NONE")
                and len(frames) == 4 * expected
            )
    except (wave.Error, EOFError):
        valid = False
    verify(f"{label} · glasshouse.wav, stereo PCM16, 44100 Hz, {expected} frames", valid)
    if not valid:
        return None
    samples = array("h", frames)
    if sys.byteorder != "little":
        samples.byteswap()
    return samples


def _energy(samples):
    return math.sqrt(sum(s * s for s in samples) / len(samples))


def _pads(page):
    # Prefer explicit step labels. Otherwise identify rows by layout, separating
    # adjacent transport and mute controls from the 16 pads in a row.
    return page.locator("[aria-pressed]:visible").evaluate_all(r"""nodes=>{
      const rows = [];
      const pads = nodes.map((e,index)=>{
        const r=e.getBoundingClientRect(), y=r.top+r.height/2;
        const label=e.getAttribute('aria-label')||e.title||'';
        return {index,x:r.left,y,right:r.right,w:r.width,on:e.getAttribute('aria-pressed'),
          step:/\bstep\s*\d+/i.test(label)};
      });
      const labeled=pads.filter(p=>p.step);
      if (labeled.length===64) return labeled;
      pads.forEach(p=>{
        let row=rows.find(group=>Math.abs(group[0].y-p.y)<2);
        if(!row) rows.push(row=[]);
        row.push(p);
      });
      return rows.map(row=>{
        if(row.length<=16) return row;
        const widths=row.map(p=>p.w).sort((a,b)=>a-b);
        const median=widths[Math.floor(widths.length/2)];
        return row.filter(p=>Math.abs(p.w-median)<=1);
      }).filter(row=>row.length===16)
          .sort((a,b)=>a[0].y-b[0].y).flatMap(row=>row.sort((a,b)=>a.x-b.x));
    }""")


def _fits(pads, width):
    return len(pads) == 64 and all(
        pad["x"] >= -1
        and pad["right"] <= width + 1
        and (i % 16 == 0 or pads[i - 1]["right"] <= pad["x"] + 1)
        for i, pad in enumerate(pads)
    )


def _playback(page, verify, display):
    # Listen for real Web Audio graph activity, without patching the page.
    cdp = page.context.new_cdp_session(page)
    contexts = {}
    nodes = {}
    connections = []

    def context(event):
        ctx = event["context"]
        if ctx["contextType"] == "realtime":
            contexts[ctx["contextId"]] = ctx["contextState"]

    cdp.on("WebAudio.contextCreated", context)
    cdp.on("WebAudio.contextChanged", context)
    cdp.on(
        "WebAudio.audioNodeCreated",
        lambda e: nodes.update({e["node"]["nodeId"]: e["node"]["nodeType"]}),
    )
    cdp.on("WebAudio.nodesConnected", connections.append)
    cdp.send("WebAudio.enable")
    if contexts:
        # Chromium reports existing contexts but not existing nodes when enabling
        # tracing. Re-open the original unmodified page to observe early wiring.
        page.reload()
        page.wait_for_timeout(350)
    _control(page, "play").click()

    def pad_styles():
        return page.locator("[aria-pressed]:visible").evaluate_all("""pads=>pads.map(e=>{
          const css=getComputedStyle(e);
          return [css.backgroundColor,css.boxShadow,css.borderColor,css.outlineColor,
            e.className,e.parentElement.className,e.getAttribute('aria-current')].join('|');
        })""")

    frames = []
    traces = set()
    for _ in range(5):
        page.wait_for_timeout(140)
        frames.append(pad_styles())
        if display is not None:
            traces.add(display.screenshot())
    verify("Animated display during playback", len(traces) >= 2)
    verify(
        "Live Web Audio graph connected to the output",
        any(
            contexts.get(event["contextId"]) == "running"
            and nodes.get(event["destinationId"]) == "AudioDestination"
            for event in connections
        ),
    )
    verify(
        "Playhead traverses the grid",
        sum(len(set(column)) > 1 for column in zip(*frames)) >= 3
        and len({tuple(f) for f in frames}) >= 3,
    )
    bpm = _number_control(page, "bpm", "tempo|bpm|beats per minute", 60, 180)
    _set(bpm, 60)
    # Count distinct illuminated pad patterns during half a bar, including
    # both endpoints. At the old tempo we would see all sixteen columns.
    changing = page.evaluate("""async () => {
      const pads=Array.from(document.querySelectorAll('[aria-pressed]')).filter(p=>p.offsetWidth);
      const states=new Set(), start=performance.now();
      while(performance.now()-start<2000){
        states.add(pads.map(p=>[p.className,p.parentElement.className,p.getAttribute('aria-current')].join('/')).join('|'));
        await new Promise(r=>setTimeout(r,30));
      }
      return states.size;
    }""")
    verify(
        "Live change to 60 BPM advances eight steps in two seconds",
        bpm is not None and 7 <= changing <= 10,
    )
    _control(page, "stop").click()
    page.wait_for_timeout(350)
    stopped = pad_styles()
    page.wait_for_timeout(300)
    verify(
        "Stop halts the playhead and returns to Play",
        _control(page, "play").is_visible() and stopped == pad_styles(),
    )
    cdp.detach()


def sound(page, verify):
    bpm = _number_control(page, "bpm", "tempo|bpm|beats per minute", 60, 180)
    verify(
        "Tempo input has the requested #bpm ID",
        bpm is not None and bpm.get_attribute("id") == "bpm",
    )
    verify(
        "Tempo range 60–180, starts at 120 BPM",
        bpm is not None and bpm.evaluate("e=>+e.min===60 && +e.max===180 && +e.value===120"),
    )
    viewport = page.viewport_size
    page.set_viewport_size({"width": 360, "height": 765})
    page.wait_for_timeout(200)
    phone = _pads(page)
    verify(
        "All 16 steps fit without overlapping on a phone",
        _fits(phone, 360),
    )
    page.set_viewport_size(viewport)
    page.wait_for_timeout(180)

    def pattern():
        # Check ARIA conformance separately from button behavior.
        return [{"1": "true", "0": "false"}.get(p["on"], p["on"]) for p in _pads(page)]

    def button(name):
        _control(page, name).click()
        page.wait_for_timeout(100)

    pads = _pads(page)
    initial = pattern()
    verify("All 16 steps fit without overlapping on desktop", _fits(pads, viewport["width"]))
    verify(
        "Four rows of 16 pads with valid aria-pressed",
        len(pads) == 64 and all(p["on"] in ("true", "false") for p in pads),
    )
    verify(
        "Each track starts with a pattern",
        all("true" in initial[i : i + 16] for i in range(0, 64, 16)),
    )
    plots = _plots(page)
    display = plots[0] if plots else None
    button("clear")
    verify("Clear turns all pads off", pattern() == ["false"] * 64)
    silent_view = display.screenshot() if display else None
    cleared = _mix(page, verify, "Cleared", 120)
    verify("Clear exports silence", cleared is not None and not any(cleared))
    button("undo")
    verify("Undo restores the cleared pattern", pattern() == initial)
    # A first click can initialize the audio engine and light a flat baseline.
    # Compare two settled states after interaction but before pressing Play.
    verify(
        "Display distinguishes restored mix from silence before Play",
        display is not None and display.screenshot() != silent_view,
    )
    original = _mix(page, verify, "Opening pattern", 120)
    verify(
        "Sound in both channels",
        original is not None and all(_energy(original[ch::2]) > 1 for ch in (0, 1)),
    )

    def tap(step):
        target = _pads(page)[step]
        page.locator("[aria-pressed]:visible").nth(target["index"]).click()

    tap(7)
    edited = initial.copy()
    edited[7] = "false" if initial[7] == "true" else "true"
    verify("Editing changes only the selected pad", pattern() == edited)
    button("undo")
    verify("Undo restores the edited pad", pattern() == initial)
    _playback(page, verify, display)
    button("clear")
    _set(bpm, 90)
    tap(8)
    solo = _mix(page, verify, "One hit at 90 BPM", 90)
    verify(
        "Edited WAV contains a hit halfway through the bar",
        solo is not None
        and not any(solo[: len(solo) // 2 - 8])
        and _energy(solo[len(solo) // 2 : 9 * len(solo) // 16]) > 1,
    )
    mutes = page.get_by_role(
        "button", name=re.compile(r"mute|^m$|^(kick|snare|(?:hi[- ]?)?hat|glass)$", re.I)
    )
    levels = [
        el
        for el in page.locator("input[type=range]:visible").all()
        if bpm is None or not el.and_(bpm).count()
    ]
    verify("Mute and level for all four tracks", mutes.count() >= 4 and len(levels) >= 4)

    def nearest(controls):
        first_y = _pads(page)[0]["y"]
        return min(
            controls,
            key=lambda el: abs(
                el.evaluate("e=>{const r=e.getBoundingClientRect();return r.y+r.height/2}")
                - first_y
            ),
        )

    if mutes.count() >= 4:
        mute = nearest(mutes.all())
        mute.click()
        muted = _mix(page, verify, "Muted", 90)
        verify(
            "Muted track exports silence",
            solo is not None and any(solo) and muted is not None and not any(muted),
        )
        mute.click()
    if len(levels) >= 4:
        level = nearest(levels)
        _set(level, level.evaluate("e=>+e.min"))
        quiet = _mix(page, verify, "Minimum level", 90)
        verify(
            "Reducing level reduces exported signal",
            quiet is not None and solo is not None and _energy(quiet) < _energy(solo),
        )
    button("reset")
    verify("Reset restores initial pattern", pattern() == initial)
