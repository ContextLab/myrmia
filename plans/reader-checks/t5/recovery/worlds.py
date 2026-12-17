"""Author-controlled facts and expectations. No reader, tokenizer or scorer imports."""

from dataclasses import asdict, dataclass
import json


@dataclass(frozen=True)
class Example:
    name: str
    goal: str
    documents: tuple[str, ...]
    # These choices simulate the worker. The expectation is a separate authored value.
    proposal: str
    selected: tuple[int, ...]
    answer: str | None
    necessary: tuple[int, ...] = ()
    minimum_depth: int = 0


QUESTION = "How long did the test of the sensor chosen for the mission of Cloud Point last?"
FIRST = "The only mission of Cloud Point was Silver Trail."
LINK = "For the mission Silver Trail, the team chose a sensor called Night Wind."
LAST = "The test of Night Wind lasted nine minutes."


def routes():
    ids = (1, 2, 3)

    def case(key, first=FIRST, link=LINK, last=LAST, *, answer=None):
        return Example(
            key, QUESTION, (first, link, last), "540 seconds", ids, answer, ids if answer else ()
        )

    yield case("chosen", answer="540 seconds")
    yield case(
        "passive",
        link="A sensor named Night Wind was selected for the mission Silver Trail by the team.",
        answer="540 seconds",
    )
    for key, predicate in [
        ("negative", "did not choose"),
        ("rejected", "rejected"),
        ("possible", "might have chosen"),
        ("considered", "considered"),
        ("conditional", "would choose"),
        ("reported", "was rumored to have chosen"),
        ("denied", "denied choosing"),
    ]:
        yield case(key, link=LINK.replace("chose", predicate))
    yield case("wrong_role", link=LINK.replace("a sensor", "a camera"))
    yield case("other_mission", link=LINK.replace("Silver Trail", "Green Lake"))
    yield case(
        "successor",
        link=LINK.replace("mission Silver Trail", "successor to the mission Silver Trail"),
    )
    yield case("precedes", first=FIRST.replace("was", "preceded"))
    yield case(
        "photograph",
        link="The team behind Silver Trail examined a photograph of a sensor called Night Wind.",
    )
    yield case("other_measure", last="The test of Clear Sky lasted nine minutes.")
    yield case("tentative_measure", last="The test of Night Wind might have lasted nine minutes.")
    yield case(
        "erratum",
        link=LINK
        + " Erratum. That report was false. The team never chose any sensor for the mission.",
    )
    yield case(
        "opposing_conditions",
        first="Only if the council approved funding would Cloud Point have a mission called Silver Trail.",
        link="Only if the council declined funding would the team choose for Silver Trail a sensor called Night Wind.",
    )
    yield case(
        "incompatible_worlds",
        first="In version one only, the mission of Cloud Point was Silver Trail. In version two it was Green Lake.",
        link="In version two only, the team chose for Silver Trail a sensor called Night Wind. In version one it chose Clear Sky.",
    )
    yield Example("reverse", QUESTION, (LAST, LINK, FIRST), "540 seconds", ids, "540 seconds", ids)
    yield Example(
        "renamed",
        "How long did the test of the sensor chosen for the mission of Fern Valley last?",
        (
            "The only mission of Fern Valley was Quiet River.",
            "For the mission Quiet River, the team chose a sensor called Azure Lake.",
            "The test of Azure Lake lasted eight minutes.",
        ),
        "480 seconds",
        ids,
        "480 seconds",
        ids,
    )


def surfaces():
    task = "How long did the talk last?"
    for key, source, proposal, extra, answer in [
        ("words", "eleven minutes", "11 minutes", "", "eleven minutes"),
        ("alias", "eleven minutes", "11 min", "", "eleven minutes"),
        ("digits", "11 minutes", "eleven minutes", "", "11 minutes"),
        ("precision", "11.00 minutes", "11 minutes", "", "11 minutes"),
        ("different_scale", "eleven minutes", "660 seconds", "", "660 seconds"),
        ("conversion", "eleven minutes", "660 seconds", "Answer in seconds.", "660 seconds"),
        ("requested_digits", "eleven minutes", "11 minutes", "Use digits.", "11 minutes"),
        (
            "requested_quote",
            "eleven minutes",
            "eleven minutes",
            "Use a direct quote.",
            "eleven minutes",
        ),
        ("wrong_quote", "eleven minutes", "11 minutes", "Use a direct quote.", None),
        ("no_copy", "eleven minutes", "11 minutes", "Do not quote the duration.", "11 minutes"),
        ("no_copy_exact", "eleven minutes", "eleven minutes", "Do not quote the duration.", None),
        ("title_only", "eleven minutes", "11 minutes", "Do not quote the title.", "eleven minutes"),
        (
            "conflicting",
            "eleven minutes",
            "eleven minutes",
            "Use a direct quote. Do not quote the duration.",
            None,
        ),
        ("bare", "eleven minutes", "11", "", None),
        ("wrong_magnitude", "eleven minutes", "11.000001 minutes", "", None),
        ("wrong_unit", "eleven minutes", "11 hours", "", None),
    ]:
        for before in [False, True] if extra else [False]:
            question = (extra + " " + task if before else task + " " + extra).strip()
            yield Example(
                key + ("_prefix" if before else ""),
                question,
                (f"The talk lasted {source}.",),
                proposal,
                (1,),
                answer,
                (1,) if answer else (),
            )


def distant():
    # The two worlds differ only in the choice. Both measurements remain visible.
    def case(key, link, citation, proposal, answer, late="The archive closed for repairs."):
        documents = (
            FIRST,
            "The committee filed a request for new chairs.",
            LAST,
            "The first test sheet was printed on recycled paper.",
            "The council's annual meeting was held in the library.",
            link,
            "The control room overlooked the lake.",
            "The laboratory had an emergency exit.",
            "The test of Clear Sky lasted seven minutes.",
            late,
        )
        ids = (1, 6, citation)
        return Example(key, QUESTION, documents, proposal, ids, answer, ids if answer else (), 3)

    changed = LINK.replace("Night Wind", "Clear Sky")
    yield case("night", LINK, 3, "540 seconds", "540 seconds")
    yield case("sky", changed, 9, "420 seconds", "420 seconds")
    yield case("stale", changed, 3, "540 seconds", None)
    yield case(
        "late_veto",
        LINK,
        3,
        "540 seconds",
        None,
        "Correction to the mission record. No sensor was chosen for the mission Silver Trail.",
    )
    yield case(
        "late_rival",
        LINK,
        3,
        "540 seconds",
        None,
        "The only sensor chosen for the mission Silver Trail was Clear Sky, not Night Wind.",
    )
    yield case("qualified", LINK.replace("chose", "might have chosen"), 3, "540 seconds", None)
    yield case(
        "distinct_mission",
        LINK,
        3,
        "540 seconds",
        "540 seconds",
        "For a different mission named Green Lake, the team chose a sensor called Clear Sky.",
    )


def payload():
    cases = [asdict(case) for group in (routes, surfaces, distant) for case in group()]
    return json.dumps(cases, ensure_ascii=False, indent=2) + "\n"


if __name__ == "__main__":
    import sys

    sys.stdout.write(payload())
