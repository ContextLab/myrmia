"""Exercise an offline gallery application inside a sandboxed Chromium frame."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

from myrmia.browser import CSP
from .automatic import _browser
from .routing import audit


def button(app, name):
    control = app.get_by_role("button", name=re.compile(name, re.I)).first
    if name == "swap" and not control.count():
        return app.get_by_title(re.compile("swap", re.I)).first
    return control


def print_checks(page, app, check):
    canvas = app.locator("canvas").first

    def pixels():
        page.wait_for_timeout(120)
        return canvas.evaluate("""c => {
          const data = c.getContext('2d').getImageData(0,0,c.width,c.height).data;
          let hash = 2166136261;
          for (let i=0; i<data.length; ++i) hash=Math.imul(hash ^ data[i],16777619);
          return hash;
        }""")

    first = pixels()
    check("4:5 artwork", canvas.evaluate("c => Math.abs(c.width-c.height*0.8)<=1"))
    check(
        "Visible ink and paper",
        canvas.evaluate("""c => {
      const data=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
      let bright=0,dark=0;
      for(let i=0;i<data.length;i+=16) {
        if(data[i]>130) bright++;
        if(data[i]<60) dark++;
      }
      return bright>data.length/1600 && dark>data.length/160;
    }"""),
    )
    controls = ["twist", "weave", "phase"]

    def values():
        return [app.locator("#" + k).input_value() for k in controls]

    check("Initial controls", values() == ["3", "240", "0"])
    previous = first
    for control, value in zip(controls, ["5", "315", "75"]):
        slider = app.locator("#" + control)
        slider.fill(value)
        now = pixels()
        check(control.title() + " redraws the plate", now != previous)
        previous = now
    palettes = ("Glacier", "Iris", "Ember")
    check("Three named palette buttons", all(button(app, p).count() for p in palettes))
    for palette in palettes:
        swatch = button(app, palette)
        if not swatch.count():
            swatch = app.get_by_title(palette, exact=True).first
        swatch.click()
        now = pixels()
        check(palette + " changes the ink", now != previous)
        previous = now
    button(app, "next seed").click()
    check("Seed changes the shape", pixels() != previous)
    button(app, "undo").click()
    check(
        "Undo restores previous pixels and values",
        pixels() == previous and values() == ["5", "315", "75"],
    )
    with page.expect_download() as event:
        button(app, "export|download").click()
    data = event.value.path().read_bytes()
    check("Download named afterimage.png", event.value.suggested_filename == "afterimage.png")
    check(
        "1600 × 2000 PNG",
        data.startswith(b"\x89PNG\r\n\x1a\n") and struct.unpack(">II", data[16:24]) == (1600, 2000),
    )
    import base64

    check(
        "Downloaded pixels match current edition",
        canvas.evaluate(
            """async (c, url) => {
      const image = new Image(); image.src=url; await image.decode();
      const probe=document.createElement("canvas");probe.width=c.width;probe.height=c.height;
      const ctx=probe.getContext("2d");ctx.drawImage(image,0,0,c.width,c.height);
      const a=ctx.getImageData(0,0,c.width,c.height).data;
      const b=c.getContext("2d").getImageData(0,0,c.width,c.height).data;
      return a.every((v,i)=>v===b[i]);
    }""",
            "data:image/png;base64," + base64.b64encode(data).decode(),
        ),
    )
    button(app, "reset").click()
    check(
        "Reset returns original pixels and controls",
        pixels() == first and values() == ["3", "240", "0"],
    )


def rail_checks(page, app, check):
    origin = app.locator("#from")
    destination = app.locator("#to")
    export = button(app, "export|download|save")

    route = app.locator("#route, #route-display").first
    minutes_display = app.locator("#minutes, #minutes-display").first
    check(
        "Requested minutes and route IDs",
        app.locator("#minutes").count() == app.locator("#route").count() == 1,
    )

    def track():
        return app.locator(
            "svg line"
        ).evaluate_all("""els=>els.filter(el=>parseFloat(getComputedStyle(el).strokeWidth)>=2
           && el.getBoundingClientRect().width+el.getBoundingClientRect().height>4)
          .map(el=>[el.getAttribute("x1"),el.getAttribute("y1"),el.getAttribute("x2"),el.getAttribute("y2"),getComputedStyle(el).strokeWidth,getComputedStyle(el).opacity])""")

    initial = track()
    check("All thirteen track segments drawn", len(initial) == 13)
    check(
        "Three legs highlighted with thicker strokes",
        len(initial) == 13
        and sum(
            float(e[4][:-2]) > min(float(segment[4][:-2]) for segment in initial) for e in initial
        )
        == 3,
    )

    def trip(minutes, *stops):
        eta = minutes_display.inner_text().strip()
        details = route.inner_text()
        return eta == str(minutes) and bool(re.search(".*?".join(stops), details, re.I | re.S))

    def close(name):
        box = app.get_by_role("checkbox", name=re.compile(name, re.I))
        if not box.count():
            box = app.locator("input#" + name)
        box.check()

    check(
        "All ten station choices",
        origin.locator("option").count() == destination.locator("option").count() == 10,
    )
    check("Initial journey via Opera in 14 minutes", trip(14, "Port", "Museum", "Opera", "Beach"))
    check("Transfer to Mint", "mint" in route.inner_text().lower())
    close("Coral")
    check("Rerouting changes the track display", track() != initial)
    check(
        "Closing Coral reroutes via Civic in 16 minutes",
        trip(16, "Port", "Market", "Civic", "Beach"),
    )
    button(app, "swap").click()
    check("Swap reverses stops", trip(16, "Beach", "Civic", "Market", "Port"))
    with page.expect_download() as event:
        export.click()
    check("Download named meridian.json", event.value.suggested_filename == "meridian.json")
    saved = json.loads(event.value.path().read_bytes())
    check(
        "Saved detour has current stops and duration",
        all(
            saved.get(key) == value
            for key, value in {
                "from": "Beach",
                "to": "Port",
                "minutes": 16,
                "stops": ["Beach", "Civic", "Market", "Port"],
            }.items()
        ),
    )
    for line in ("Blue", "Amber", "Violet", "Mint"):
        close(line)
    body = app.locator("body").inner_text()
    check(
        "No route and no stale intermediate stop",
        "no route" in body.lower() and "Civic" not in route.inner_text(),
    )
    check("No disconnected export", export.is_disabled())
    button(app, "reset").click()
    check(
        "Reset restores connections and export",
        trip(14, "Port", "Museum", "Opera", "Beach")
        and export.is_enabled()
        and not app.locator("input:checked").count(),
    )
    destination.select_option(label="Port")
    check("Zero-minute trip names the station", trip(0, "Port"))
    origin.select_option(label="North")
    check("North to Port stays on Amber", trip(15, "North", "Garden", "Market", "Port"))
    destination.select_option(label="East")
    check("North to East stays on Violet", trip(9, "North", "Ridge", "East"))


def inspect(browser, key, source, screenshot):
    checks = []
    errors = []

    def check(label, ok):
        checks.append([label, bool(ok)])

    with browser.new_context(viewport=dict(width=870, height=755)) as context:
        context.route("**/*", lambda route: route.abort())
        context.route_web_socket("**/*", lambda ws: ws.close())
        page = context.new_page()
        page.set_default_timeout(2600)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_content(
            '<style>*{margin:0;border:0}iframe{width:100%;height:100%}</style><iframe sandbox="allow-scripts allow-downloads"></iframe>'
        )
        page.locator("iframe").evaluate(
            "(el, html)=>el.srcdoc=html",
            '<!doctype html><meta http-equiv="Content-Security-Policy" content="'
            + CSP
            + '">'
            + source,
        )
        page.wait_for_timeout(450)
        app = page.frame_locator("iframe")
        page.screenshot(path=screenshot)
        try:
            (print_checks if key == "print" else rail_checks)(page, app, check)
        except Exception as exc:
            check(f"Stopped at {str(exc).splitlines()[0]}", False)
        if key == "rail" and "data-myrmia-functions" in source:
            failures = audit(app)
            print("Supplied solver failures:", len(failures), failures[:3])
        for width in (870, 360):
            page.set_viewport_size(dict(width=width, height=755))
            page.wait_for_timeout(180)
            check(
                f"Fits {width}px",
                app.locator("body").evaluate(
                    "()=>document.documentElement.scrollWidth<=innerWidth+1"
                ),
            )
        check("No script errors", not errors)
        if errors:
            print(errors[:2])
    return dict(
        task=key,
        sha256=hashlib.sha256(source.encode()).hexdigest(),
        suite=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        checks=checks,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", choices=("print", "rail"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--versions", nargs="+", default=["solo", "team"])
    args = parser.parse_args()
    with _browser() as browser:
        for name in args.versions:
            if not name.isidentifier():
                parser.error("Use a version name without a path")
            path = args.folder / name
            report = inspect(
                browser,
                args.key,
                path.with_suffix(".html").read_text(encoding="utf-8"),
                path.with_suffix(".png"),
            )
            path.with_suffix(".checks.json").write_text(json.dumps(report, indent=2))
            print(name, len(report["checks"]), [k for k, v in report["checks"] if not v])


if __name__ == "__main__":
    main()
