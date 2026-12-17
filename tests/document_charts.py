"""Check the archived scores, bar lengths and direction of every document comparison."""

import math
from pathlib import Path


def _chart(page, name, birds, measures):
    picker = page.locator(f"#{name}-metric")
    picker.wait_for()
    bars = page.locator(f"#{name}-bars")
    assert bars.locator(".bird").count() == birds
    assert picker.locator("option").count() == len(measures)
    for index, (denominator, values) in enumerate(measures):
        picker.select_option(str(index))
        legend = page.locator(f"#{name}-legend").inner_text()
        # Negative denominators count failures. Zero means an absolute cost or time.
        assert ("↑ Higher is better" if denominator > 0 else "↓ Lower is better") in legend
        assert page.locator(f"#{name}-note").inner_text()
        labels = bars.locator("strong").all_text_contents()
        widths = bars.locator(".track > div").evaluate_all(
            "els => els.map(e => parseFloat(e.style.width))"
        )
        scale = abs(denominator) or max(values)
        for label, width, value in zip(labels, widths, values, strict=True):
            if denominator == 100:
                assert label == f"{value:.2f} / 100"
            elif denominator:
                assert label.startswith(f"{value}/{scale} · ") and label.endswith("%")
            else:
                assert label.removesuffix(" s") == f"{value:,}"
            assert math.isclose(width, 100 * value / scale, abs_tol=0.001)
        assert picker.evaluate(
            "e=>{const p=e.closest('.experiment');return p.scrollWidth<=p.clientWidth+1}"
        )


def document_charts(page, folder):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(Path(folder, "oz-results.html").resolve().as_uri())
    _chart(
        page,
        "oz",
        6,
        [
            (16, [0, 0, 0, 14, 0, 13, 13, 15]),
            (16, [0, 0, 1, 14, 3, 15, 16, 15]),
            (16, [0, 0, 16, 16, 0, 15, 16, 16]),
            (16, [0, 0, 0, 16, 0, 13, 13, 16]),
            (2, [0, 0, 0, 1, 0, 2, 2, 2]),
            (0, [16, 16, 16, 16, 16, 34, 16, 16]),
        ],
    )
    page.goto(Path(folder, "benchmark.html").resolve().as_uri())
    _chart(
        page,
        "hotpot",
        2,
        [
            (64, [17, 18, 43, 29]),
            (64, [1, 2, 23, 11]),
            (64, [1, 2, 29, 14]),
            (100, [8.86, 12.20, 63.72, 38.22]),
            (100, [34.98, 39.40, 77.21, 54.11]),
            (100, [20.45, 21.54, 78.44, 49.09]),
            (0, [64, 192, 64, 192]),
            (0, [0, 1, 0, 20]),
            (0, [111761, 134021, 117875, 121397]),
            (0, [124.7, 152.9, 270.1, 483.6]),
        ],
    )
    _chart(
        page,
        "visibility",
        2,
        [
            (64, [6, 25]),
            (160, [61, 87]),
            (-64, [19, 14]),
            (-64, [36, 0]),
            (100, [11.57, 38.22]),
        ],
    )
    _chart(
        page,
        "replay",
        0,
        [
            (64, [17, 40, 43]),
            (64, [1, 21, 23]),
            (0, [64, 117, 64]),
            (0, [0, 99210, 117875]),
            (0, [111761, 210971, 117875]),
        ],
    )
    page.goto(Path(folder, "passage.html").resolve().as_uri())
    _chart(
        page,
        "passage",
        4,
        [
            (64, [1, 2, 1, 3, 6, 0]),
            (64, [17, 18, 13, 22, 21, 8]),
            (64, [1, 2, 4, 8, 13, 4]),
            (100, [8.86, 12.20, 16.07, 20.20, 30.65, 1.74]),
            (64, [64, 6, 49, 64, 49, 49]),
            (-64, [5, 36, 12, 1, 0, 1]),
            (0, [64, 192, 64, 64, 64, 128]),
            (0, [111761, 134021, 35527, 104156, 38656, 83026]),
            (0, [124.65, 152.88, 37.72, 158.59, 62.81, 165.97]),
        ],
    )
    _chart(
        page,
        "count",
        2,
        [
            (256, [104, 103]),
            (256, [217, 231]),
            (256, [15, 19]),
            (100, [32.45, 33.07]),
            (0, [159106, 192769]),
        ],
    )
    assert not errors, errors
