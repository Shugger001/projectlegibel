from copy import deepcopy
from dataclasses import replace

from services.machine_learning.model import metrics
from services.machine_learning.screening import screen_report
from tests.unit.test_machine_learning import run, samples


def test_regimes_fit_training_only_and_report_empty_coverage():
    original = run()
    changed = tuple(
        replace(sample, features=(*sample.features[:2], 100.0, *sample.features[3:]))
        if index >= 20
        else sample
        for index, sample in enumerate(samples())
    )
    stressed = run(changed)
    assert stressed["model"] == original["model"]
    assert stressed["segmentation_policy"] == original["segmentation_policy"]
    regimes = original["evaluation"]["TEST"]["segments"]["volatility"]
    assert regimes["LOW"]["sample_count"] == 20
    assert regimes["HIGH"]["classification_and_calibration"] is None
    assert stressed["evaluation"]["TEST"]["segments"]["volatility"]["HIGH"]["sample_count"] == 20
    assert original["evidence_screen"]["status"] == "INSUFFICIENT_STATISTICAL_EVIDENCE"
    assert original["evidence_screen"]["approval_granted"] is False


def test_instrument_and_session_group_totals_match_split():
    data = tuple(replace(sample, symbol="TEST_EURUSD") for sample in samples())
    report = run(data)
    for split in report["evaluation"].values():
        for groups in split["segments"].values():
            assert sum(group["sample_count"] for group in groups.values()) == 20
        assert "TEST_EURUSD" in split["segments"]["instrument"]
        assert split["segments"]["utc_time_bucket"]["UTC_08_16"]["sample_count"] == 20


def test_perfect_predictions_and_full_scope_still_cannot_approve_model():
    report = {"status": "DRAFT_OFFLINE_MODEL", "execution_eligible": False, "evaluation": {}}
    diagnostic = metrics((0, 1) * 150, (0.0, 1.0) * 150)
    group = {
        "sample_count": 100,
        "classification_and_calibration": metrics((0, 1) * 50, (0.0, 1.0) * 50),
    }
    for name in ("VALIDATION", "TEST"):
        report["evaluation"][name] = {
            "classification_and_calibration": diagnostic,
            "training_prevalence_baseline": metrics((0, 1) * 150, (0.5,) * 300),
            "segments": {
                "instrument": {
                    "TEST_EURUSD": {
                        "sample_count": 300,
                        "classification_and_calibration": diagnostic,
                    }
                },
                "utc_time_bucket": {
                    key: deepcopy(group) for key in ("UTC_00_08", "UTC_08_16", "UTC_16_24")
                },
                "volatility": {key: deepcopy(group) for key in ("LOW", "MIDDLE", "HIGH")},
            },
        }
    screen = screen_report(report)
    assert screen["status"] == "STATISTICAL_SCREEN_ONLY"
    assert not screen["approval_granted"] and not screen["execution_eligible"]
    assert screen["validation_status"] == "DRAFT"
    report["evaluation"]["TEST"]["segments"]["volatility"]["LOW"]["sample_count"] = 999
    assert "MISSING_OR_MALFORMED_EVALUATION" in screen_report(report)["reason_codes"]


def test_malformed_nonfinite_and_unknown_reports_fail_closed():
    assert screen_report({})["status"] == "INSUFFICIENT_STATISTICAL_EVIDENCE"
    report = run()
    report["evaluation"]["TEST"]["classification_and_calibration"]["brier_score"] = float("nan")
    assert "MISSING_OR_MALFORMED_EVALUATION" in screen_report(report)["reason_codes"]


def test_calibration_error_uses_weighted_bin_differences():
    assert metrics((0, 1), (0.0, 1.0))["expected_calibration_error"] == 0
    assert metrics((0, 0), (0.8, 0.8))["expected_calibration_error"] == 0.8
