from services.market_data.holdout_plan import inspect as inspect_holdout_plan
from services.market_data.quality_report import public_quality
from services.research.operator_readiness import assess
from tests.market_helpers import NOW


def test_operator_readiness_stays_locked_without_percentages(tmp_path):
    report = assess(now=NOW, root=tmp_path)
    assert report["status"] == "OPERATOR_READINESS"
    assert report["execution_eligible"] is False
    assert report["live_unlocked"] is False
    assert report["empirical_acceptance"] is False
    assert report["command_channel_armed"] is False
    names = [section["name"] for section in report["sections"]]
    assert names == [
        "software",
        "windows_telemetry",
        "market_data",
        "licensing",
        "historical_costs",
        "calendar",
        "holdout",
        "reconciliation",
        "empirical_acceptance",
        "live_trading_lock",
    ]
    live = next(item for item in report["sections"] if item["name"] == "live_trading_lock")
    assert live["state"] == "LIVE_LOCKED"
    windows = next(item for item in report["sections"] if item["name"] == "windows_telemetry")
    assert windows["state"] == "NOT_CURRENT"
    assert report["session"]["observation_current"] is False
    assert all(item["empirical_acceptance"] is False for item in report["empirical_items"])


def test_quality_report_forbids_mid_price_and_does_not_accept_empty_folder(tmp_path):
    report = public_quality(tmp_path)
    assert report["mid_price_substitution"] == "FORBIDDEN"
    assert report["backtest_eligible"] is False
    assert report["empirical_acceptance"] is False
    assert report["status"] == "NO_STORED_DIAGNOSTICS"


def test_holdout_plan_does_not_accept_missing_or_skipped_archives(tmp_path):
    report = inspect_holdout_plan(folder=tmp_path, protocol=tmp_path / "missing.json")
    assert report["status"] == "NO_VALID_HOLDOUT"
    assert report["new_plan"] == "MISSING"
    assert report["empirical_acceptance"] is False
    assert report["repeated_tuning_against_holdout"] == "FORBIDDEN"
