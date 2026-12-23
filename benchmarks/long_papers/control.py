"""Exercise only the hash-verified evaluator on synthetic controls in a separate process."""

from benchmarks.short_grade import evaluator

from .study import DATA

if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable verification")
    evaluator(DATA)
    print("14 evaluator controls passed")
