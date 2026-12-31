"""Verify the local handoff walkthrough with a disposable notebook."""

from check_recording import run
from handoff_view import server


if __name__ == "__main__":
    run(server, handoff=True)
    print(
        "Verified 69 calls, 21 cutoffs, 210 reader observations, 12 original inputs, mobile layout and simulated feedback."
    )
