"""Explicit research evidence screening. Never approval or execution authority."""

import math
from typing import Any

from pydantic import Field

from services.market_data.schemas import StrictModel


class EvidencePolicy(StrictModel):
    version: str = "research_screen_1"
    minimum_out_of_sample: int = Field(default=100, ge=20, le=10000)
    minimum_each_class: int = Field(default=20, ge=1, le=5000)
    minimum_accepted: int = Field(default=30, ge=1, le=10000)
    minimum_segment: int = Field(default=30, ge=1, le=10000)
    maximum_brier: float = Field(default=0.25, ge=0, le=1, allow_inf_nan=False)
    maximum_calibration_error: float = Field(default=0.10, ge=0, le=1, allow_inf_nan=False)


def screen_report(report: dict[str, Any], policy: EvidencePolicy | None = None) -> dict[str, Any]:
    policy = policy or EvidencePolicy()
    reasons = []
    if (
        report.get("status") != "DRAFT_OFFLINE_MODEL"
        or report.get("execution_eligible") is not False
    ):
        reasons.append("UNRECOGNIZED_DRAFT_REPORT")
    try:
        for name in ("VALIDATION", "TEST"):
            split = report["evaluation"][name]
            values = split["classification_and_calibration"]
            baseline = split["training_prevalence_baseline"]
            for key in ("sample_count", "positive_count", "negative_count", "accepted_count"):
                if type(values[key]) is not int or values[key] < 0:
                    raise ValueError("Invalid count")
            for value in (
                values["brier_score"],
                values["expected_calibration_error"],
                baseline["brier_score"],
            ):
                if (
                    type(value) not in (float, int)
                    or not math.isfinite(value)
                    or not 0 <= value <= 1
                ):
                    raise ValueError("Invalid diagnostic")
            if (
                values["sample_count"] != values["positive_count"] + values["negative_count"]
                or values["accepted_count"] > values["sample_count"]
            ):
                raise ValueError("Inconsistent counts")
            if values["sample_count"] < policy.minimum_out_of_sample:
                reasons.append(f"{name}_SAMPLE_TOO_SMALL")
            if min(values["positive_count"], values["negative_count"]) < policy.minimum_each_class:
                reasons.append(f"{name}_CLASS_COVERAGE_TOO_SMALL")
            if values["accepted_count"] < policy.minimum_accepted:
                reasons.append(f"{name}_FILTERED_SAMPLE_TOO_SMALL")
            if values["brier_score"] > policy.maximum_brier:
                reasons.append(f"{name}_BRIER_SCREEN_FAILED")
            if values["brier_score"] >= baseline["brier_score"]:
                reasons.append(f"{name}_NO_BRIER_IMPROVEMENT_OVER_TRAINING_PREVALENCE")
            if values["expected_calibration_error"] > policy.maximum_calibration_error:
                reasons.append(f"{name}_CALIBRATION_SCREEN_FAILED")
            segments = split["segments"]
            if "UNSPECIFIED" in segments["instrument"] or not segments["instrument"]:
                reasons.append(f"{name}_INSTRUMENT_SCOPE_UNKNOWN")
            for dimension in ("instrument", "utc_time_bucket", "volatility"):
                groups = segments[dimension]
                if not groups:
                    raise ValueError("Missing segmentation")
                expected = (
                    {"UTC_00_08", "UTC_08_16", "UTC_16_24"}
                    if dimension == "utc_time_bucket"
                    else {"LOW", "MIDDLE", "HIGH"}
                    if dimension == "volatility"
                    else set(groups)
                )
                if set(groups) != expected:
                    raise ValueError("Missing or unexpected segment categories")
                dimension_count = 0
                for group, diagnostic in groups.items():
                    count = diagnostic["sample_count"]
                    if type(count) is not int or count < 0:
                        raise ValueError("Invalid segment count")
                    if count:
                        detail = diagnostic["classification_and_calibration"]
                        if detail["sample_count"] != count:
                            raise ValueError("Segment diagnostic count mismatch")
                        for metric in ("brier_score", "expected_calibration_error"):
                            value = detail[metric]
                            if (
                                type(value) not in (int, float)
                                or not math.isfinite(value)
                                or not 0 <= value <= 1
                            ):
                                raise ValueError("Invalid segment diagnostic")
                        if (
                            detail["brier_score"] > policy.maximum_brier
                            or detail["expected_calibration_error"]
                            > policy.maximum_calibration_error
                        ):
                            reasons.append(
                                f"{name}_{dimension.upper()}_{group}_DIAGNOSTIC_SCREEN_FAILED"
                            )
                    dimension_count += count
                    if count < policy.minimum_segment:
                        reasons.append(f"{name}_{dimension.upper()}_{group}_INSUFFICIENT_COVERAGE")
                if dimension_count != values["sample_count"]:
                    raise ValueError("Segment totals disagree with split")
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        reasons.append("MISSING_OR_MALFORMED_EVALUATION")
    return {
        "status": "INSUFFICIENT_STATISTICAL_EVIDENCE" if reasons else "STATISTICAL_SCREEN_ONLY",
        "policy": policy.model_dump(),
        "reason_codes": list(dict.fromkeys(reasons)),
        "validation_status": "DRAFT",
        "execution_eligible": False,
        "approval_granted": False,
        "external_requirements": [
            "INDEPENDENT_SOURCE_AND_LABEL_VALIDATION",
            "INTEGRATED_OUT_OF_SAMPLE_PORTFOLIO_VALIDATION",
            "FROZEN_HOLDOUT_REVIEW",
            "EXPLICIT_MODEL_APPROVAL",
        ],
        "interpretation": "Heuristic research screening, not a confidence bound or proof of calibration/profitability. Empty regimes remain unsupported.",
    }
