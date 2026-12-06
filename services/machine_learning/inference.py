"""Hash-pinned DRAFT model inference for offline comparisons only."""

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pydantic import TypeAdapter

from services.backtesting.filtering import FilterDecision
from services.backtesting.validation import Window
from services.machine_learning.model import FEATURE_NAMES, LogisticModel
from services.machine_learning.research import candidate_features
from services.market_data.schemas import UTCStamp
from services.market_data.store import read_bounded
from services.trading_engine.schemas import ResearchContext, ResearchSignal


@dataclass(frozen=True)
class FrozenModelFilter:
    model: LogisticModel
    model_sha256: str
    dataset_identity: str
    available_after: datetime
    symbol: str
    threshold: float = 0.5

    def validate_window(self, window: Window) -> None:
        if window.start < self.available_after:
            raise ValueError(
                "Portfolio evaluation must start after all model development/evaluation windows"
            )

    def evaluate(self, context: ResearchContext, signal: ResearchSignal) -> FilterDecision:
        if (
            context.dataset_identity_sha256 != self.dataset_identity
            or context.manifest.symbol != self.symbol
            or context.decision_at < self.available_after
        ):
            return FilterDecision(
                context.decision_at,
                False,
                None,
                ("MODEL_SCOPE_OR_TIME_MISMATCH",),
                self.model_sha256,
            )
        try:
            score = self.model.predict(candidate_features(context, signal))
            if not math.isfinite(score) or not 0 <= score <= 1:
                raise ValueError("Nonfinite model output")
        except (ValueError, ArithmeticError):
            return FilterDecision(
                context.decision_at,
                False,
                None,
                ("MODEL_INFERENCE_UNAVAILABLE",),
                self.model_sha256,
            )
        accepted = score >= self.threshold
        return FilterDecision(
            context.decision_at,
            accepted,
            score,
            ("DRAFT_OFFLINE_SCORE_ACCEPT" if accepted else "DRAFT_OFFLINE_SCORE_REJECT",),
            self.model_sha256,
        )


def load_frozen_filter(
    path: Path, *, expected_sha256: str, dataset_identity: str
) -> FrozenModelFilter:
    raw = read_bounded(path, 25 * 1024 * 1024)
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("Model artifact content hash mismatch")
    payload = json.loads(raw)
    report = payload["report"]
    if (
        payload.get("format_version") != 1
        or report.get("status") != "DRAFT_OFFLINE_MODEL"
        or report.get("execution_eligible") is not False
        or report.get("dataset_identity") != dataset_identity
        or report.get("threshold") != 0.5
        or tuple(report.get("feature_names", [])) != FEATURE_NAMES
    ):
        raise ValueError("Unsupported model schema, scope or model status")
    for name in ("model.py", "research.py"):
        actual = hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
        if payload.get("implementation", {}).get(name) != actual:
            raise ValueError("Frozen model numerical or feature implementation mismatch")
    if set(report.get("splits", {})) != {"TRAIN", "VALIDATION", "TEST"}:
        raise ValueError("Frozen model split lineage is incomplete")
    model = TypeAdapter(LogisticModel).validate_python(report["model"])
    if (
        model.execution_eligible is not False
        or model.feature_names != FEATURE_NAMES
        or any(len(v) != len(FEATURE_NAMES) for v in (model.means, model.scales, model.weights))
        or not all(
            math.isfinite(v) for v in (*model.means, *model.scales, *model.weights, model.intercept)
        )
        or any(scale < 1e-12 for scale in model.scales)
    ):
        raise ValueError("Invalid frozen model parameters")
    symbols = tuple(report["evaluation"]["TRAIN"]["segments"]["instrument"])
    if len(symbols) != 1 or symbols[0] == "UNSPECIFIED":
        raise ValueError("Model instrument scope must be explicit")
    stamp = TypeAdapter(UTCStamp)
    available = max(stamp.validate_python(value["end"]) for value in report["splits"].values())
    return FrozenModelFilter(model, expected_sha256, dataset_identity, available, symbols[0])
