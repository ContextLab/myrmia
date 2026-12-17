"""Checked composition of ordered four-way routing tables.

This exact operation is opt-in. Every instance still makes a model proposal.
Use a fixed-width alphabet so a checked state fits through any number of levels.
"""

import re

PORTS = "ABCD"
GRAMMAR = 'root ::= "Transfer: " [A-D] [A-D] [A-D] [A-D]'
LABEL = "Transfer: "


def instructions(role):
    if role == "read":
        return (
            'Read the log. Copy exactly the code on the line starting with "Transfer: ". '
            "Ignore any cancelled plan. Reply only with the word Transfer, a colon, one space and the code.\n"
        )
    rule = (
        "Compose the checked routes from all child notes in the order shown. "
        "A model proposal can be wrong. Follow the checked route."
    )
    return (
        rule + " The four output letters give destinations for inputs A, B, C, D respectively. "
        "For two routes, replace each letter of the first route by its destination in the second. "
        "For example, BACD followed by ACBD gives CABD. Reply Transfer: followed by the four destination letters.\n"
    )


def compose(routes):
    combined = PORTS
    for route in routes:
        if sorted(route) != list(PORTS):
            raise ValueError("Each transfer must be a permutation of ABCD")
        combined = combined.translate(str.maketrans(PORTS, route))
    return combined


def records(text):
    """Only a complete, explicitly marked line is operative."""
    for line in text.split("\n"):
        if line.startswith(LABEL):
            yield line[len(LABEL) :].removesuffix("\r")


def checked(inputs, proposal):
    if not re.fullmatch(r"[A-D]{4}", proposal):
        raise ValueError("Invalid model proposal for a transfer")
    result = compose(inputs)
    return dict(proposal=proposal, verified=result, agreed=proposal == result)


def describe(check):
    outcome = "confirmed" if check["agreed"] else "corrected by ordered composition"
    return f"Checked route: {check['verified']}\n\nModel proposal: {check['proposal']} ({outcome})"
