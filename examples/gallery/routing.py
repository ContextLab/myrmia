"""Check the supplied rail engine in an isolated browser, independently of the map."""

from itertools import combinations

# One row per line, with the cumulative travel time from its first stop.
LINES = {
    "Amber": {"Port": 0, "Market": 4, "Garden": 9, "North": 15},
    "Coral": {"Port": 0, "Museum": 3, "Opera": 7, "East": 10},
    "Mint": {"Garden": 0, "Opera": 3, "Beach": 7},
    "Violet": {"North": 0, "Ridge": 5, "East": 9, "Beach": 12},
    "Blue": {"Market": 0, "Civic": 4, "Beach": 9},
}
STATIONS = sorted(set().union(*LINES.values()))


def durations(closed):
    """All-pairs distances via min-plus closure over rides, including boarding costs."""
    cost = {(a, b): float("inf") for a in STATIONS for b in STATIONS}
    for name, line in LINES.items():
        if name not in closed:
            for a, b in combinations(line, 2):
                cost[a, b] = cost[b, a] = min(cost[a, b], abs(line[a] - line[b]) + 3)
    for via in STATIONS:
        for a, b in cost:
            cost[a, b] = min(cost[a, b], cost[a, via] + cost[via, b])
    for a, b in cost:
        cost[a, b] = 0 if a == b else cost[a, b] - 3
    return cost


def valid(a, b, closed, answer, expected):
    """Accept ties only with a legal path and matching duration."""
    if expected == float("inf"):
        return answer is None
    if not isinstance(answer, dict) or answer.get("minutes") != expected:
        return False
    stops = answer.get("stops")
    lines = answer.get("lines")
    if not (
        isinstance(stops, list)
        and isinstance(lines, list)
        and len(stops) == 1 + len(lines)
        and stops[0] == a
        and stops[-1] == b
    ):
        return False
    spent = 0
    previous = None
    for x, y, name in zip(stops, stops[1:], lines):
        if not isinstance(name, str) or name in closed or name not in LINES:
            return False
        line = LINES[name]
        if (
            x not in list(line)
            or y not in list(line)
            or abs(list(line).index(x) - list(line).index(y)) != 1
        ):
            return False
        spent += abs(line[x] - line[y]) + 3 * int(previous is not None and previous != name)
        previous = name
    return spent == expected


def audit(app):
    """Check all 3,200 endpoint and closure combinations in an existing sandbox."""
    failures = []
    for n in range(6):
        for closed in combinations(LINES, n):
            costs = durations(closed)
            answers = app.locator("body").evaluate(
                """(_, [closed, pairs]) =>
              pairs.map(([a,b])=>fastest(a,b,new Set(closed)))""",
                [closed, list(costs)],
            )
            if len(answers) != len(costs):
                raise ValueError("Incomplete route results")
            for (a, b), answer in zip(costs, answers):
                if not valid(a, b, closed, answer, costs[a, b]):
                    failures.append((a, b, closed))
    return failures


def main():
    """Run the solver audit separately from paired user-interface checks."""
    import argparse
    from pathlib import Path

    from .automatic import _browser
    from myrmia.browser import CSP

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page", type=Path)
    args = parser.parse_args()
    with _browser() as browser, browser.new_context(service_workers="block") as context:
        context.route("**/*", lambda r: r.abort())
        context.route_web_socket("**/*", lambda ws: ws.close())
        page = context.new_page()
        page.set_content('<iframe sandbox="allow-scripts"></iframe>')
        source = args.page.read_text(encoding="utf-8")
        page.locator("iframe").evaluate(
            "(el,source)=>el.srcdoc=source",
            '<!doctype html><meta http-equiv="Content-Security-Policy" content="'
            + CSP
            + '">'
            + source,
        )
        app = page.frame_locator("iframe")
        app.locator("#minutes").wait_for()
        failures = audit(app)
        print(f"{3200 - len(failures)} of 3200 journeys passed")
        if failures:
            print("First failures", failures[:5])
            raise SystemExit(1)


if __name__ == "__main__":
    main()
