"""Serve the board on a free loopback port and read its live state."""

import json
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from myrmia import Client

with TemporaryDirectory() as folder, Client(folder) as client:
    with client.board() as url:
        run = client.feedback().wait(30)
        with urlopen(url, timeout=5) as page:
            assert b"Myrmia" in page.read()
        with urlopen(f"{url}/api/state?run_id={run.id}", timeout=5) as response:
            tasks = json.load(response)["tasks"]
        assert all(task["status"] == "done" for task in tasks)
        digests = [t["digest"] for t in tasks if t["digest"]]
        assert len(digests) == 2 and len(set(digests)) == 1
        print(run.artifacts()[0].read_text().splitlines()[0])
        print(len(tasks), "tasks done")
