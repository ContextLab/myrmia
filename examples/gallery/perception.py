"""Replay two additional behavioral probes independently of the published gallery scores.

Run with the browser extra installed. A completed comparison can include failed probes.
Missing controls, an unavailable meter or another measurement error return exit status 1.
"""

import argparse
import base64
import hashlib
import json
import math
import os
import re
from pathlib import Path

from myrmia.browser import CSP, URL


# Decode compositor screenshots in a clean page with its own canvas API.
# Keep pixels that go dark when the magnitude filter excludes every earthquake.
_MOMENTS = """async images => {
  const [full, empty] = await Promise.all(images.map(async data => {
    const image = new Image();
    image.src = "data:image/png;base64," + data;
    await image.decode();
    return image;
  }));
  const {width, height} = full;
  if (width !== empty.width || height !== empty.height)
    throw new Error("Filtering changed plot dimensions");
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d", {willReadFrequently:true});
  const [a,b] = [full,empty].map(img => {
    ctx.drawImage(img,0,0);
    return ctx.getImageData(0,0,width,height).data;
  });
  let n=0, x=0, y=0, xx=0, yy=0, xy=0;
  const left=Math.ceil(.06*width), top=Math.ceil(.06*height);
  for (let j=top; j<height-top; j++) for (let i=left; i<width-left; i++) {
    const p=4*(j*width+i);
    if (Math.max(a[p]-b[p],a[p+1]-b[p+1],a[p+2]-b[p+2]) < 45) continue;
    n++; x+=i; y+=j; xx+=i*i; yy+=j*j; xy+=i*j;
  }
  return {width,height,n,x,y,xx,yy,xy};
}"""


def _geometry(width, height, n, x, y, xx, yy, xy):
    """Principal-axis standard deviations detect diagonal as well as vertical lines."""
    result = dict(width=width, height=height, changed_pixels=n, passed=False)
    if n < max(70, 0.0004 * width * height):
        return dict(result, reason="Too few visible pixels respond to the event filter")
    a, b, c = xx / n - (x / n) ** 2, xy / n - x * y / n**2, yy / n - (y / n) ** 2
    delta = math.hypot(a - c, 2 * b)
    major = math.sqrt(max(0, (a + c + delta) / 2))
    minor = math.sqrt(max(0, (a + c - delta) / 2))
    ratio = minor / major if major else 0
    result.update(major_px=round(major, 2), minor_px=round(minor, 2), axis_ratio=round(ratio, 4))
    # A bright stroke or narrow trail should not count as an event cloud.
    if minor < max(3, min(width, height) * 0.01) or ratio < 0.055:
        return dict(result, reason="Event pixels collapse to a narrow line")
    return dict(result, passed=True, reason="Event pixels span both principal axes")


def _atlas(page, folder, name):
    plots = page.locator("canvas:visible, svg:visible").all()
    if not plots:
        raise ValueError("No visible atlas plot")

    def area(plot):
        box = plot.bounding_box()
        return box["height"] * box["width"]

    plot = max(plots, key=area)
    images = []
    for state in ("full", "empty"):
        if state == "empty":
            page.locator("#mag").fill("7.5")
            page.locator("#mag").blur()
        page.wait_for_timeout(400)
        png = plot.screenshot(path=folder / f"{name}-{state}.png")
        images.append(base64.b64encode(png).decode("ascii"))
    decoder = page.context.new_page()
    return _geometry(**decoder.evaluate(_MOMENTS, images))


# Tap the rendered stereo mix in parallel. Keep the original path to destination
# and mirror targeted disconnects. Offline WAV rendering never enters these tracks.
_TAP = """(() => {
  const {connect,disconnect} = AudioNode.prototype;
  const taps = new Map();
  let frames=0, peak=0, failure="";
  async function capture(track) {
    const reader = new MediaStreamTrackProcessor({track}).readable.getReader();
    for (;;) {
      const {done,value} = await reader.read();
      if (done) return;
      const samples = new Float32Array(value.numberOfFrames);
      for (let i=0; i<value.numberOfChannels; i++) {
        value.copyTo(samples,{planeIndex:i,format:"f32-planar"});
        for (const s of samples) peak = Math.max(peak, Math.abs(s));
      }
      frames += value.numberOfFrames;
      value.close();
    }
  }
  AudioNode.prototype.connect = function(dest,...args) {
    const result = connect.call(this,dest,...args);
    if (dest instanceof AudioDestinationNode && dest.context instanceof AudioContext) {
      if (!taps.has(dest)) {
        const tap = dest.context.createMediaStreamDestination();
        // Keep capturing zero-valued frames when the last voice disconnects.
        // This track has no connection to the audible destination.
        const zero = dest.context.createConstantSource();
        zero.offset.value = 0;
        connect.call(zero,tap);
        zero.start();
        taps.set(dest,tap);
        capture(tap.stream.getAudioTracks()[0]).catch(e=>failure=String(e));
      }
      connect.call(this,taps.get(dest),...args);
    }
    return result;
  };
  AudioNode.prototype.disconnect = function(...args) {
    const result = disconnect.apply(this,args);
    if (taps.has(args[0])) disconnect.call(this,taps.get(args[0]),...args.slice(1));
    return result;
  };
  window.readOutput = () => {
    const reading={frames,peak,failure,running:[...taps.keys()].some(
      d=>d.context.state==="running")};
    frames=peak=0;
    return reading;
  };
})()"""


def _sound(page):
    def sample(ms):
        page.wait_for_timeout(ms)
        signal = page.evaluate("window.readOutput()")
        if signal["failure"]:
            raise ValueError(signal["failure"])
        if signal["running"] and signal["frames"] == 0:
            raise ValueError("No audio frames were captured from a running context")
        return round(signal["peak"], 6)

    page.get_by_role("button", name=re.compile(r"\bplay\b", re.I)).first.click()
    play = sample(2200)
    page.get_by_role("button", name=re.compile(r"\bstop\b", re.I)).first.click()
    # Allow release tails, then observe a full four-beat bar at the default 120 BPM.
    sample(650)
    after = [sample(550) for _ in range(4)]
    result = dict(play_peak=play, play_ms=2200, stop_peaks=after, grace_ms=650, window_ms=550)
    if play < 0.001:
        return dict(result, passed=False, reason="Playback produced no measurable signal")
    if max(after) >= 0.001:
        return dict(result, passed=False, reason="Audio remains after Stop")
    return dict(result, passed=True, reason="Playback produced signal and Stop silenced it")


def measure(browser, task, source, folder, name):
    """Use one network-isolated context per unmodified page."""
    context = browser.new_context(viewport={"width": 870, "height": 755}, service_workers="block")
    try:
        page = context.new_page()
        page.set_default_timeout(3000)

        def route(request):
            if request.request.url == URL and request.request.resource_type == "document":
                request.fulfill(
                    body=source,
                    content_type="text/html; charset=utf-8",
                    headers={"Content-Security-Policy": CSP},
                )
            else:
                request.abort()

        context.route("**/*", route)
        context.route_web_socket("**/*", lambda socket: socket.close())
        if task == "sound":
            page.add_init_script(_TAP)
        page.goto(URL)
        return _sound(page) if task == "sound" else _atlas(page, folder, name)
    finally:
        context.close()


def _pages(args):
    gallery = Path(__file__).parents[2] / "docs" / "gallery.json"
    for piece in json.loads(gallery.read_text(encoding="utf-8")):
        task = piece["id"]
        if task not in ("atlas", "sound"):
            continue
        for version in piece["versions"]:
            source = version["source"].encode("utf-8")
            if hashlib.sha256(source).hexdigest() != version["sha256"]:
                raise ValueError("Gallery page differs from the archived version")
            yield task, version["name"], source
        if path := getattr(args, task):
            yield task, "Automatic", path.read_bytes()


def main(argv=None):
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output", type=Path, help="New folder for report.json and atlas screenshots"
    )
    parser.add_argument("--atlas", type=Path, help="Saved automatic Fault Lines HTML")
    parser.add_argument("--sound", type=Path, help="Saved automatic Glasshouse HTML")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("Choose a new output folder")
    args.output.mkdir(parents=True)
    report = []
    with sync_playwright() as driver:
        browser = driver.chromium.launch(
            executable_path=os.getenv("CHROMIUM") or None, chromium_sandbox=True
        )
        for task, version, source in _pages(args):
            name = task + "-" + re.sub(r"[^a-z0-9]+", "-", version.lower())
            row = dict(task=task, version=version, sha256=hashlib.sha256(source).hexdigest())
            try:
                row.update(measure(browser, task, source, args.output, name))
            except Exception as exc:
                row.update(passed=None, error=str(exc)[:300])
            report.append(row)
            print(f"{name}: {row.get('reason') or row['error']}", flush=True)
            (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        browser.close()
    return int(any(item["passed"] is None for item in report))


if __name__ == "__main__":
    raise SystemExit(main())
