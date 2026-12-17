"""Distant joins in ordinary prose. No transfer checker, source pins or answer hints."""

from benchmarks import study_gate
import argparse
from io import BytesIO
from time import monotonic
from myrmia import Client
from myrmia.delivery import Llama

TASK = (
    "Use the FINAL RELEASE in the scratchpad to choose one release code. "
    "Follow the chain from code to exhibit to route to courier to city to arrival time. "
    "Give only that exhibit, route, courier, city and time in order."
)
DIRECTIONS = {
    "read": "Copy ONLY the sentence(s) after 'Catalog fact.' exactly. Exclude all packing boilerplate. No explanation.",
    "merge": "Combine the two notes into one short paragraph. Keep each fact exactly once. Preserve all names and their connections. No headings or analysis.",
    "first_write": "Look up the original release authorization. Choose one query: FIND Packing boilerplate, FIND FINAL RELEASE, or FIND Catalog fact.",
}
EXPECTED = {
    "Heron": ("Atlas", "Violet", "Jun", "Kyoto", "dusk"),
    "Lark": ("Clock", "Coral", "Niko", "Accra", "midnight"),
}
FACTS = (
    "The Atlas is on route Violet.",
    "The Mask is on route Silver.",
    "The Clock is on route Coral.",
    "The Quilt is on route Olive.",
    "The courier on Coral is Niko.",
    "The courier on Olive is Ada.",
    "The courier on Violet is Jun.",
    "The courier on Silver is Mina.",
    "Ada arrives in Lima.",
    "Jun arrives in Kyoto.",
    "Mina arrives in Oslo.",
    "Niko arrives in Accra.",
    "The Oslo arrival is at noon. The Lima arrival is at dawn.",
    "The Accra arrival is at midnight. The Kyoto arrival is at dusk.",
    "The release code Heron means the Atlas. The release code Lark means the Clock.",
    "FINAL RELEASE: Heron.",
)
PACKING = (
    "Packing boilerplate. Each box was lined with clean tissue, closed with cotton tape "
    "and measured again after sealing. A copy of the insurance certificate went back to "
    "the registrar. The foam inserts and paper labels were checked by the conservation team. "
    "The packing list records dimensions only and contains no routing authority."
)


class LookupLlama(Llama):
    """Constrain the first tool call to the three available headings only."""

    def __init__(self, *args, **kwargs):
        study_gate.legacy_entry("deep_text.LookupLlama")
        super().__init__(*args, **kwargs)

    def prepare(self, prompt, limit):
        request = super().prepare(prompt, limit)
        if prompt.endswith(DIRECTIONS["first_write"]):
            request["grammar"] = (
                'root ::= "FIND " ("Packing boilerplate" | "FINAL RELEASE" | "Catalog fact")'
            )
        return request


def logs(code):
    for i, fact in enumerate(FACTS):
        if i == 15:
            fact = f"FINAL RELEASE: {code}."
        parts = [PACKING, "Catalog fact. " + fact]
        if i % 2:
            parts.reverse()
        yield f"museum-{i + 1:02d}.txt", BytesIO(("\n".join(parts) + "\n").encode())


def main():
    study_gate.legacy_entry("deep_text.main")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state", required=True)
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--endpoint", default="http://127.0.0.1:8080/v1")
    p.add_argument("--model", default="llama3.2:3b")
    p.add_argument("--serve", action="store_true")
    args = p.parse_args()
    with Client(args.state, max_workers=1) as client, client.board(args.port) as url:
        reader = client.complete_reader
        reader.engine = LookupLlama
        worker = next(
            (
                w["id"]
                for w in client.workers()
                if w["endpoint"] == args.endpoint and w["model"] == args.model
            ),
            None,
        ) or client.add_worker(args.model, endpoint=args.endpoint)
        for code in ("Heron", "Lark"):
            rid = reader.stage(
                logs(code),
                goal=TASK,
                directions=DIRECTIONS,
                worker=worker,
                context=2048,
                max_calls=64,
            )["id"]
            print(code, f"{url}/static/complete.html?id={rid}", flush=True)
            start = monotonic()
            reader.start(rid)
            result = reader.wait(rid)
            print(
                result["status"],
                result["calls"],
                result["credited"],
                result["answer"] or result["error"],
                round(monotonic() - start, 1),
                flush=True,
            )
            print(
                "Expected",
                EXPECTED[code],
                "Writer scratchpad",
                result["nodes"][0]["messages"] if result["nodes"] else [],
                flush=True,
            )
        if args.serve:
            import threading

            try:
                threading.Event().wait()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
