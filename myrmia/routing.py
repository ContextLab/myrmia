"""Local, opt-in routing. A classifier can select only an explicitly configured route."""

from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Real
from collections.abc import Callable, Iterable, Mapping, Sequence


def _score(value):
    if not isinstance(value, Real) or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


@dataclass(frozen=True)
class ConfidenceGate:
    """Keep predictions scoring at least cutoff. Missing scores always defer.

    A cutoff of None defers everything. Scores can be any finite numbers with
    larger values indicating more confidence. Fit separately for each model,
    prompt and workload.
    """

    cutoff: float | None

    def __post_init__(self):
        if self.cutoff is not None and _score(self.cutoff) is None:
            raise ValueError("Expected a finite cutoff")

    @classmethod
    def fit(
        cls,
        calibration: Iterable[tuple[float | None, bool]],
        *,
        max_error: float,
        min_kept: int = 20,
    ) -> ConfidenceGate:
        """Keep the largest whole score groups meeting an empirical error target."""
        if not 0 <= max_error <= 1 or type(min_kept) is not int or min_kept < 1:
            raise ValueError("Use a fraction from 0 to 1 and a positive minimum count")
        groups = {}
        for score, correct in calibration:
            if type(correct) is not bool:
                raise ValueError("Correctness must be boolean")
            score = _score(score)
            if score is None:
                continue
            n, missed = groups.get(score, (0, 0))
            groups[score] = (n + 1, missed + int(not correct))
        cutoff = None
        total = errors = 0
        for score in sorted(groups, reverse=True):
            n, missed = groups[score]
            total += n
            errors += missed
            if total >= min_kept and errors / total <= max_error:
                cutoff = score
        return cls(cutoff)

    def accepts(self, score: float | None) -> bool:
        """Whether to keep a prediction without a second opinion."""
        score = _score(score)
        return self.cutoff is not None and score is not None and score >= self.cutoff

    def referrals(self, scores: Sequence[float | None]) -> list[int]:
        """Return the zero-based positions to send to the fallback worker."""
        return [i for i, score in enumerate(scores) if not self.accepts(score)]


@dataclass(frozen=True)
class Route:
    """An enabled chat worker ID and permission to consider task decomposition."""

    worker: str
    plan: bool = True

    def __post_init__(self):
        if (
            not isinstance(self.worker, str)
            or not self.worker.strip()
            or type(self.plan) is not bool
        ):
            raise ValueError("Expected a worker ID and a boolean planning flag")


@dataclass(frozen=True)
class Decision:
    """Where the prompt will go, including the reason for falling back."""

    route: Route
    label: str | None
    score: float | None
    reason: str


class Router:
    """Map a trusted scoring callback to a fixed set of destinations.

    The callback sees the prompt only and returns a label and a higher-is-better
    score. It runs in the caller's process, outside the run budget. Use a local
    classifier for private data. Callback exceptions stop submission.
    """

    def __init__(
        self,
        classify: Callable[[str], tuple[str, float | None]],
        routes: Mapping[str, Route],
        *,
        fallback: Route,
        gate: ConfidenceGate,
    ):
        if (
            not callable(classify)
            or not isinstance(gate, ConfidenceGate)
            or not routes
            or not isinstance(fallback, Route)
            or any(
                not isinstance(k, str) or not k.strip() or not isinstance(v, Route)
                for k, v in routes.items()
            )
        ):
            raise ValueError("Provide a classifier, confidence gate and named routes")
        self._classify = classify
        self._routes = dict(routes)
        self._fallback = fallback
        self._gate = gate

    def decide(self, prompt: str) -> Decision:
        """Preview the chosen destination without contacting a worker."""
        label, score = self._classify(prompt)
        if not isinstance(label, str) or label not in self._routes:
            return Decision(self._fallback, None, None, "unknown label")
        score = _score(score)
        if score is None:
            return Decision(self._fallback, label, None, "missing score")
        if not self._gate.accepts(score):
            return Decision(self._fallback, label, score, "below cutoff")
        return Decision(self._routes[label], label, score, "accepted")


class IntentClassifier:
    """Local word and character TF-IDF classifier. Training needs myrmia[routing].

    Use fit on labeled prompts, then calibrate a ConfidenceGate on separate
    examples. Scores measure the gap between the two leading SVM classes.
    """

    def __init__(self, model):
        self._model = model

    @classmethod
    def fit(cls, examples: Iterable[tuple[str, str]]) -> IntentClassifier:
        """Train on (prompt, route label) pairs. No downloads or GPU required."""
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.pipeline import make_pipeline, make_union
        from sklearn.svm import LinearSVC

        texts, labels = zip(*examples, strict=True)
        if any(not isinstance(x, str) or not x.strip() for x in (*texts, *labels)):
            raise ValueError("Use nonempty prompts and route labels")
        features = make_union(
            TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, token_pattern=r"(?u)\b\w+\b"),
            TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True),
        )
        return cls(
            make_pipeline(features, LinearSVC(C=1, random_state=42, dual=True)).fit(texts, labels)
        )

    def predict(self, prompts: Sequence[str]) -> list[tuple[str, float]]:
        """Score a batch in input order. A prompt with no known features abstains."""
        import numpy as np

        if not len(prompts):
            return []
        features = self._model[0].transform(prompts)
        scores = self._model[1].decision_function(features)
        if scores.ndim == 1:
            scores = np.column_stack((-scores, scores))
        result = []
        for row, count in zip(scores, features.getnnz(axis=1), strict=True):
            top = int(row.argmax())
            gap = row[top] - np.partition(row, -2)[-2]
            result.append(
                (str(self._model.classes_[top]), float(gap)) if count and gap > 0 else ("", 0.0)
            )
        return result

    def __call__(self, prompt: str) -> tuple[str, float]:
        return self.predict([prompt])[0]


@dataclass(frozen=True)
class DelegationPolicy:
    """Decide whether to reuse a small worker's result or run a stronger worker.

    Fit on matched, independently checked outcomes. A loss means that accepting
    the cheaper answer would turn a correct fallback into an error. A missing
    score always selects the fallback. The target is an empirical fraction of
    *all* examples, not a guarantee for new requests.
    """

    gate: ConfidenceGate

    @classmethod
    def fit(
        cls,
        calibration: Iterable[tuple[float | None, bool, bool]],
        *,
        max_loss: float = 0.02,
    ) -> DelegationPolicy:
        """Keep the most results within a loss budget, without breaking score ties.

        Supply (confidence, small_correct, fallback_correct) per example. Gains
        on other questions do not offset losses. Do not include evaluation rows.
        """
        if not 0 <= max_loss <= 1:
            raise ValueError("Use a loss fraction between zero and one")
        total = 0
        losses = {}
        for score, small, fallback in calibration:
            if type(small) is not bool or type(fallback) is not bool:
                raise ValueError("Expected checked outcomes for both workers")
            total += 1
            score = _score(score)
            if score is not None:
                losses[score] = losses.get(score, 0) + int(fallback and not small)
        if not total:
            raise ValueError("Provide paired calibration examples")
        errors = 0
        cutoff = None
        for score in sorted(losses, reverse=True):
            errors += losses[score]
            if errors / total > max_loss:
                break
            cutoff = score
        return cls(ConfidenceGate(cutoff))

    def resolve(self, result: str, score: float | None, fallback: Callable[[], str]) -> str:
        """Call the fallback lazily. The caller controls permissions and budgets."""
        if result.strip() and self.gate.accepts(score):
            return result
        return fallback()
