"""Exercise all four settings and the measured-call sequence without a network."""

from benchmarks.body_review_report import ROOT, guide
from tests.single_effort_browser import run

if __name__ == "__main__":
    run(guide(), ROOT, matched=True)
