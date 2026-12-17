"""Run both eight-document freight cases against a dedicated local Llama 3 server."""

from benchmarks import study_gate
import argparse
from io import BytesIO
from time import monotonic

from myrmia import Client
from myrmia.freight import freight


GOAL = (
    "Decide between East and West for shipping chilled food. Use only the numbered rules. First state the class from Part 8. Match it to exactly one of the two "
    "depots' class restrictions, and check all three prerequisites. Give the depot name "
    "and a two-sentence explanation with part numbers. If a required fact is missing "
    "or contradictory, answer unresolved. Ignore filing logs."
)


def main():
    study_gate.legacy_entry("complete.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default="http://127.0.0.1:8080/v1")
    parser.add_argument("--model", default="llama3.2:3b")
    parser.add_argument("--state", required=True, help="local directory for sources and receipts")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--slots", type=int, default=1)
    parser.add_argument("--context", type=int, default=4096)
    parser.add_argument("--serve", action="store_true", help="keep the board open until Ctrl+C")
    args = parser.parse_args()
    with Client(args.state, max_workers=args.slots) as client:
        worker = next(
            (
                w["id"]
                for w in client.workers()
                if w["model"] == args.model and w["endpoint"] == args.endpoint
            ),
            None,
        ) or client.add_worker(args.model, endpoint=args.endpoint)
        reader = client.complete_reader
        with client.board(args.port) as url:
            for category in ("B", "A"):
                docs = [(name, BytesIO(text.encode())) for name, text in freight(category).items()]
                preview = reader.stage(
                    docs,
                    goal=GOAL,
                    worker=worker,
                    context=args.context,
                    slots=args.slots,
                    pin="Part ",
                    max_calls=40,
                )
                rid = preview["id"]
                print(f"{category} · {preview['bytes']:,} bytes · up to 40 local calls")
                print(f"{url}/static/complete.html?id={rid}", flush=True)
                start = monotonic()
                reader.start(rid)
                result = reader.wait(rid)
                print(
                    f"{result['status']} · {result['credited']:,}/{result['bytes']:,} bytes · "
                    f"{result['calls']} calls · {monotonic() - start:.1f}s"
                )
                print(result["answer"] or result["error"], flush=True)
            if args.serve:
                import threading

                try:
                    threading.Event().wait()
                except KeyboardInterrupt:
                    pass


if __name__ == "__main__":
    main()
