"""Run python -m benchmarks.prefill 1 or 2 in a fresh interpreter."""

from benchmarks import study_gate
from myrmia.native import Runtime
from concurrent.futures import ThreadPoolExecutor
import secrets
from threading import Barrier
import sys


def main(n):
    study_gate.legacy_entry("prefill.main")
    r = Runtime(1024, n, secrets.token_bytes(32))
    orig = r._evaluate
    barrier = Barrier(n, timeout=60)

    def evaluate(ctx, ids, offset):
        if len(ids) > 1:
            barrier.wait()
        return orig(ctx, ids, offset)

    r._evaluate = evaluate

    def trial(i):
        q = dict(
            text=(" A" * 300) + "  .\r\n🍌" + " " + str(i),
            limit=8,
            grammar='root ::= "yes" | "no"',
            nonce=secrets.token_hex(),
        )
        ans, p = r.infer(i, q)
        assert ans in ("yes", "no") and p["observed"] == p["submitted"]
        print("accepted", i, p["prefill"], p["epoch"], ans, flush=True)

    with ThreadPoolExecutor(n) as pool:
        list(pool.map(trial, range(n)))

    def bad(ctx, ids, start):
        changed = list(ids)
        if start == 0:
            changed[7] += 1
        return orig(ctx, changed, start)

    r._evaluate = bad
    for role in ["read", "merge"]:
        try:
            r.infer(0, dict(text=role + " preserved echo. Text  .", limit=6))
        except ValueError as e:
            assert "Evaluated token mismatch" in str(e), e
            print("rejected", role, e, flush=True)
        else:
            raise AssertionError(role)
    r.close()


if __name__ == "__main__":
    if sys.argv[1:] not in (["1"], ["2"]):
        raise SystemExit("Specify one or two slots")
    main(int(sys.argv[1]))
