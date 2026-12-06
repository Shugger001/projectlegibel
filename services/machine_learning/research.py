"""Point-in-time candidate features and purged chronological model evaluation."""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal

from services.backtesting.validation import Window
from services.machine_learning.model import FEATURE_NAMES, checked, fit, metrics
from services.machine_learning.screening import screen_report
from services.trading_engine.schemas import ResearchContext, ResearchSignal


@dataclass(frozen=True)
class CandidateSample:
    sample_id: str
    dataset_identity: str
    decision_at: datetime
    label_available_at: datetime
    features: tuple[float, ...]
    net_outcome: Decimal
    symbol: str = "UNSPECIFIED"


def candidate_features(context: ResearchContext, signal: ResearchSignal) -> tuple[float, ...]:
    if signal.decision_at != context.decision_at or signal.symbol != context.manifest.symbol:
        raise ValueError("Signal and input context must share a decision and symbol")
    if len(context.candles) < 4 or signal.input_available_at > context.decision_at:
        raise ValueError("Insufficient available history")
    for index, candle in enumerate(context.candles):
        if (
            not candle.completed
            or candle.bid is None
            or candle.ask is None
            or candle.closed_at > context.decision_at
            or candle.available_at > context.decision_at
        ):
            raise ValueError("Features require completed inputs available at decision time")
        if index and candle.opened_at != context.candles[index - 1].closed_at:
            raise ValueError("Features require contiguous ordered history")
    last = context.candles[-1]
    bid, ask = last.bid, last.ask
    one, three = context.candles[-2].bid, context.candles[-4].bid
    assert bid and ask and one and three
    values = (
        bid.close / one.close - 1,
        bid.close / three.close - 1,
        (bid.high - bid.low) / bid.close,
        (bid.close - bid.open) / bid.close,
        (ask.close - bid.close) / bid.close,
        Decimal(1) if signal.direction == "BUY" else Decimal(-1),
    )
    return tuple(float(value) for value in values)


def train_and_evaluate(
    samples: tuple[CandidateSample, ...],
    *,
    train: Window,
    validation: Window,
    test: Window,
    dataset_identity: str,
    target_description: str,
) -> dict[str, object]:
    """Labels must be reviewed, cost-aware candidate outcomes, not invented returns.

    Fits only TRAIN. VALIDATION/TEST are scored once at fixed threshold .5. Label
    availability is purged at every boundary; no outcome crosses into a later split.
    """
    if not train.end <= validation.start or not validation.end <= test.start:
        raise ValueError("Use disjoint chronological splits")
    if not 1 <= len(samples) <= 10000 or not target_description.strip():
        raise ValueError("Bounded reviewed samples and an explicit prediction target are required")
    checked(tuple(sample.features for sample in samples))
    if any(sample.features[2] < 0 for sample in samples):
        raise ValueError("Candle range feature cannot be negative")
    if len({sample.symbol for sample in samples} - {"UNSPECIFIED"}) > 1:
        raise ValueError("A single historical dataset cannot represent multiple instruments")
    seen: set[str] = set()
    previous: datetime | None = None
    for sample in samples:
        if (
            not isinstance(sample.symbol, str)
            or not 1 <= len(sample.symbol) <= 40
            or not sample.symbol.strip()
            or not sample.sample_id
            or sample.sample_id in seen
            or sample.dataset_identity != dataset_identity
            or sample.decision_at.utcoffset() is None
            or sample.label_available_at.utcoffset() is None
            or sample.label_available_at <= sample.decision_at
            or not isinstance(sample.net_outcome, Decimal)
            or not sample.net_outcome.is_finite()
            or (previous is not None and sample.decision_at <= previous)
        ):
            raise ValueError(
                "Samples must have unique identities, finite outcomes and ordered aware provenance"
            )
        seen.add(sample.sample_id)
        previous = sample.decision_at
    partitions = {
        name: tuple(
            s
            for s in samples
            if window.start <= s.decision_at < window.end and s.label_available_at < window.end
        )
        for name, window in (("TRAIN", train), ("VALIDATION", validation), ("TEST", test))
    }
    training = partitions["TRAIN"]
    model = fit(
        tuple(s.features for s in training), tuple(int(s.net_outcome > 0) for s in training)
    )
    volatility_values = sorted(sample.features[2] for sample in training)
    volatility_bounds = (
        volatility_values[len(training) // 3],
        volatility_values[2 * len(training) // 3],
    )
    baseline_probability = sum(s.net_outcome > 0 for s in training) / len(training)
    evaluation: dict[str, object] = {}
    for name, partition in partitions.items():
        if len(partition) < 20:
            raise ValueError(
                "Each chronological partition requires at least 20 usable labeled candidates"
            )
        labels = tuple(int(s.net_outcome > 0) for s in partition)
        scores = tuple(model.predict(s.features) for s in partition)
        accepted = tuple(s.net_outcome for s, score in zip(partition, scores) if score >= 0.5)

        def outcome_summary(outcomes: tuple[Decimal, ...]) -> dict[str, object]:
            gains = sum((v for v in outcomes if v > 0), Decimal(0))
            losses = -sum((v for v in outcomes if v < 0), Decimal(0))
            return {
                "count": len(outcomes),
                "mean_reviewed_outcome": str(sum(outcomes, Decimal(0)) / len(outcomes))
                if outcomes
                else None,
                "profit_factor_of_reviewed_outcomes": str(gains / losses) if losses else None,
            }

        def subgroup(indices: list[int]) -> dict[str, object]:
            selected = tuple(partition[i] for i in indices)
            selected_scores = tuple(scores[i] for i in indices)
            selected_labels = tuple(labels[i] for i in indices)
            return {
                "sample_count": len(selected),
                "classification_and_calibration": metrics(selected_labels, selected_scores)
                if selected
                else None,
                "training_prevalence_baseline": metrics(
                    selected_labels, (baseline_probability,) * len(selected)
                )
                if selected
                else None,
                "model_filter": outcome_summary(
                    tuple(s.net_outcome for s, p in zip(selected, selected_scores) if p >= 0.5)
                ),
                "rule_only_accept_all": outcome_summary(tuple(s.net_outcome for s in selected)),
            }

        def volatility(sample: CandidateSample) -> str:
            value = sample.features[2]
            return (
                "LOW"
                if value <= volatility_bounds[0]
                else "HIGH"
                if value > volatility_bounds[1]
                else "MIDDLE"
            )

        evaluation[name] = {
            "sample_ids": [s.sample_id for s in partition],
            "classification_and_calibration": metrics(labels, scores),
            "training_prevalence_baseline": metrics(labels, (baseline_probability,) * len(labels)),
            "segments": {
                "instrument": {
                    symbol: subgroup([i for i, s in enumerate(partition) if s.symbol == symbol])
                    for symbol in sorted({s.symbol for s in samples})
                },
                "utc_time_bucket": {
                    bucket: subgroup(
                        [
                            i
                            for i, s in enumerate(partition)
                            if s.decision_at.astimezone(UTC).hour // 8 == index
                        ]
                    )
                    for index, bucket in enumerate(("UTC_00_08", "UTC_08_16", "UTC_16_24"))
                },
                "volatility": {
                    regime: subgroup(
                        [i for i, s in enumerate(partition) if volatility(s) == regime]
                    )
                    for regime in ("LOW", "MIDDLE", "HIGH")
                },
            },
            "model_filter": outcome_summary(accepted),
            "rule_only_accept_all": outcome_summary(tuple(s.net_outcome for s in partition)),
            "note": "Reviewed candidate outcomes are not a reconciled portfolio backtest; overlap and selection alter portfolio risk.",
        }
    report: dict[str, object] = {
        "status": "DRAFT_OFFLINE_MODEL",
        "execution_eligible": False,
        "prediction_target": target_description,
        "dataset_identity": dataset_identity,
        "feature_names": FEATURE_NAMES,
        "threshold": 0.5,
        "segmentation_policy": {
            "volatility_feature": "range_fraction",
            "volatility_cutoffs_training_only": volatility_bounds,
            "time_buckets": "Fixed UTC 8-hour buckets, not exchange sessions or DST-adjusted financial centers",
            "training_prevalence": baseline_probability,
        },
        "model": asdict(model),
        "splits": {"TRAIN": asdict(train), "VALIDATION": asdict(validation), "TEST": asdict(test)},
        "evaluation": evaluation,
        "purged_or_outside_count": len(samples) - sum(len(p) for p in partitions.values()),
        "restrictions": [
            "REQUIRES_REVIEWED_LABEL_PROVENANCE",
            "NOT_INDEPENDENTLY_VALIDATED",
            "NOT_APPROVED",
            "NO_ONLINE_RETRAINING",
            "CALIBRATION_DIAGNOSTICS_ARE_NOT_A_GUARANTEE",
            "NO_PORTFOLIO_DRAWDOWN_CLAIM",
        ],
    }
    report["evidence_screen"] = screen_report(report)
    return report
