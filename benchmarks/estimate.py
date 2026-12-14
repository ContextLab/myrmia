"""Offline USD scenarios for paired benchmarks. This module never issues model calls."""

import argparse
import math
from dataclasses import dataclass

# Standard short-context input and output dollars per million, 2026-12-13.
# https://platform.claude.com/docs/en/about-claude/pricing
RATES = {
    "haiku-5.5": (0.10, 0.50),
    "sonnet-5.5": (2, 10),
    "opus-5.5": (4, 20),
    "fable-5.2": (8, 40),
}


@dataclass(frozen=True)
class Scenario:
    """Total billed tokens per call, including any billed reasoning."""

    questions: int
    inputs: int
    outputs: int
    attempts: int = 2
    repeats: int = 1
    overhead: float = 0.20

    def __post_init__(self):
        if any(
            type(x) is not int or x < 1
            for x in (self.questions, self.inputs, self.outputs, self.attempts, self.repeats)
        ):
            raise ValueError("Counts and token assumptions must be positive integers")
        if self.inputs > 100000:
            raise ValueError("Use short-context prices only for at most 100,000 input tokens")
        if not math.isfinite(self.overhead) or self.overhead < 0:
            raise ValueError("Enter a nonnegative overhead fraction")

    def estimate(self, small, large, *, referrals=0.5):
        """Return standalone costs, paired collection and projected use on new questions."""
        if not math.isfinite(referrals) or not 0 <= referrals <= 1:
            raise ValueError("Expected a referral fraction from 0 to 1")

        def price(model):
            a, b = RATES[model]
            return self.questions * self.repeats * (a * self.inputs + b * self.outputs) / 1e6

        first = price(small) * self.attempts
        full = price(large)
        paired = first + full
        return dict(
            small=first,
            baseline=full,
            benchmark=paired,
            with_overhead=paired * (1 + self.overhead),
            deployment=first + referrals * full,
        )

    def all_models(self):
        """Share all four models' recordings across the four comparisons."""
        costs = [self.estimate(model, "opus-5.5")["small"] for model in ("haiku-5.5", "sonnet-5.5")]
        costs.extend(
            self.estimate("haiku-5.5", model)["baseline"] for model in ("opus-5.5", "fable-5.2")
        )
        return sum(costs) * (1 + self.overhead)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key, default in (
        ("questions", 768),
        ("inputs", 200),
        ("outputs", 128),
        ("attempts", 2),
        ("repeats", 1),
    ):
        parser.add_argument("--" + key, type=int, default=default)
    parser.add_argument("--overhead", type=float, default=0.2)
    parser.add_argument("--referrals", type=float, default=0.5)
    args = vars(parser.parse_args())
    referrals = args.pop("referrals")
    plan = Scenario(**args)
    for small in ("haiku-5.5", "sonnet-5.5"):
        for large in ("opus-5.5", "fable-5.2"):
            costs = plan.estimate(small, large, referrals=referrals)
            print(small, large, {k: round(v, 4) for k, v in costs.items()})
    print("All four models, shared calls including overhead, USD", round(plan.all_models(), 4))


if __name__ == "__main__":
    main()
