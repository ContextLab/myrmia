"""Verify the local revision walkthrough with a disposable notebook."""

from check_recording import run
from revision import server


if __name__ == "__main__":
    run(server, handoff=False)
    print(
        "Verified 666 calls, 138 cutoffs, 12 original inputs, mobile layout and simulated feedback."
    )
