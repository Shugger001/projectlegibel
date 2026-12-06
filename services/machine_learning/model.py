"""Deterministic standardized logistic baseline; research scores are not approvals."""

import math
from dataclasses import dataclass

FEATURE_NAMES = (
    "return_1",
    "return_3",
    "range_fraction",
    "body_fraction",
    "spread_fraction",
    "direction",
)


def sigmoid(value: float) -> float:
    if value >= 0:
        return 1 / (1 + math.exp(-min(value, 700)))
    z = math.exp(max(value, -700))
    return z / (1 + z)


def checked(rows: tuple[tuple[float, ...], ...]) -> None:
    if not rows or len(rows) > 10000:
        raise ValueError("Use 1 to 10000 feature rows")
    if any(
        len(row) != len(FEATURE_NAMES) or any(not math.isfinite(v) for v in row) for row in rows
    ):
        raise ValueError("Feature names, width and finite values are mandatory")


@dataclass(frozen=True)
class LogisticModel:
    means: tuple[float, ...]
    scales: tuple[float, ...]
    weights: tuple[float, ...]
    intercept: float
    feature_names: tuple[str, ...] = FEATURE_NAMES
    execution_eligible: bool = False

    def score(self, row: tuple[float, ...]) -> float:
        checked((row,))
        return self.intercept + sum(
            w * (x - m) / s for x, m, s, w in zip(row, self.means, self.scales, self.weights)
        )

    def predict(self, row: tuple[float, ...]) -> float:
        return sigmoid(self.score(row))


def fit(
    rows: tuple[tuple[float, ...], ...],
    labels: tuple[int, ...],
    *,
    iterations: int = 500,
    learning_rate: float = 0.05,
    l2: float = 0.01,
) -> LogisticModel:
    checked(rows)
    if len(rows) != len(labels) or len(rows) < 20 or set(labels) != {0, 1}:
        raise ValueError("At least 20 paired training rows and both classes are required")
    if not 1 <= iterations <= 5000 or not 0 < learning_rate <= 1 or not 0 <= l2 <= 10:
        raise ValueError("Unsupported fitting parameters")
    n = len(rows)
    means = tuple(sum(row[j] for row in rows) / n for j in range(len(FEATURE_NAMES)))
    scales = tuple(
        max(math.sqrt(sum((row[j] - means[j]) ** 2 for row in rows) / n), 1e-12)
        for j in range(len(means))
    )
    normalized = [tuple((x - m) / s for x, m, s in zip(row, means, scales)) for row in rows]
    weights = [0.0] * len(means)
    intercept = 0.0
    for _ in range(iterations):
        errors = [
            sigmoid(intercept + sum(w * x for w, x in zip(weights, row))) - y
            for row, y in zip(normalized, labels)
        ]
        intercept -= learning_rate * sum(errors) / n
        weights = [
            w - learning_rate * (sum(e * row[j] for e, row in zip(errors, normalized)) / n + l2 * w)
            for j, w in enumerate(weights)
        ]
    result = LogisticModel(means, scales, tuple(weights), intercept)
    if not all(
        math.isfinite(v) for v in (*result.means, *result.scales, *result.weights, result.intercept)
    ):
        raise ValueError("Nonfinite model fit")
    return result


def metrics(labels: tuple[int, ...], scores: tuple[float, ...]) -> dict[str, object]:
    if not labels or len(labels) != len(scores) or any(y not in (0, 1) for y in labels):
        raise ValueError("Paired nonempty binary outcomes required")
    if any(not math.isfinite(p) or not 0 <= p <= 1 for p in scores):
        raise ValueError("Scores must be finite values in [0,1]")
    n = len(labels)
    tp = sum(y == 1 and p >= 0.5 for y, p in zip(labels, scores))
    accepted = sum(p >= 0.5 for p in scores)
    positives = sum(labels)
    calibration_error = 0.0
    bins = []
    for index in range(10):
        members = [(y, p) for y, p in zip(labels, scores) if min(int(p * 10), 9) == index]
        if members:
            calibration_error += (
                len(members) / n * abs(sum(p - y for y, p in members) / len(members))
            )
        bins.append(
            {
                "lower": index / 10,
                "count": len(members),
                "mean_score": sum(p for _, p in members) / len(members) if members else None,
                "observed_fraction": sum(y for y, _ in members) / len(members) if members else None,
            }
        )
    return {
        "sample_count": n,
        "positive_count": positives,
        "negative_count": n - positives,
        "expected_calibration_error": calibration_error,
        "accepted_count": accepted,
        "precision": tp / accepted if accepted else None,
        "recall": tp / positives if positives else None,
        "brier_score": sum((p - y) ** 2 for y, p in zip(labels, scores)) / n,
        "log_loss": -sum(
            y * math.log(max(p, 1e-15)) + (1 - y) * math.log(max(1 - p, 1e-15))
            for y, p in zip(labels, scores)
        )
        / n,
        "reliability_bins": bins,
    }
