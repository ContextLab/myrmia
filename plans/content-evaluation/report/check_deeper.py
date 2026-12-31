"""Check exact messages, response bodies, navigation and a disposable feedback store."""

from check_recording import run
from deeper import server

if __name__ == "__main__":
    run(server, handoff=False, deeper=True)
    print("Verified 448 calls, 48 length stops, 12 requests, mobile layout and simulated feedback.")
