from zipfile import ZipFile

from services.market_data.holdout_archives import (
    HoldoutArchiveProtocol,
    inspect_archives,
    public_holdout,
)


def protocol(expected=None):
    return HoldoutArchiveProtocol(
        status="AWAITING_SOURCE_TICKS",
        symbol="EURUSD",
        holdout_start_utc="2026-11-15T00:00:00Z",
        holdout_end_exclusive_utc="2026-11-21T00:00:00Z",
        required_daily_archives=("Exness_EURUSD_2026_11_15.zip", "Exness_EURUSD_2026_11_16.zip"),
        expected_sha256=expected,
    )


def test_missing_daily_zips_are_incomplete(tmp_path):
    report = inspect_archives(tmp_path, protocol())
    assert report["completeness"] == "INCOMPLETE"
    assert report["status"] == "AWAITING_SOURCE_TICKS"
    assert report["missing"] == ["Exness_EURUSD_2026_11_15.zip", "Exness_EURUSD_2026_11_16.zip"]
    assert report["backtest_eligible"] is False
    assert report["empirical_acceptance"] is False


def test_operator_skip_is_not_a_completed_holdout(tmp_path):
    skipped = protocol().model_copy(
        update={
            "status": "HOLDOUT_ARCHIVES_SKIPPED",
            "skipped": True,
            "skip_reason": "TEST_ONLY skip",
        }
    )
    report = inspect_archives(tmp_path, skipped)
    assert report["completeness"] == "OPERATOR_SKIPPED"
    assert report["status"] == "HOLDOUT_ARCHIVES_SKIPPED"
    assert report["empirical_acceptance"] is False
    assert report["backtest_eligible"] is False
    assert report["execution_eligible"] is False
    assert report["completeness"] != "ACCEPTED"


def test_present_files_are_not_session_complete_or_accepted(tmp_path):
    names = ["Exness_EURUSD_2026_11_15.zip", "Exness_EURUSD_2026_11_16.zip"]
    for name in names:
        with ZipFile(tmp_path / name, "w") as archive:
            archive.writestr("placeholder.csv", "TEST_ONLY")
    report = inspect_archives(tmp_path, protocol())
    assert report["completeness"] == "COMPLETE_FILES"
    assert report["session_schedule"] == "UNVERIFIED"
    assert report["research_import_eligible"] is False
    assert report["execution_eligible"] is False


def test_public_holdout_skip_cannot_unlock(tmp_path):
    protocol_path = tmp_path / "protocol.json"
    protocol_path.write_text(
        protocol()
        .model_copy(
            update={
                "status": "HOLDOUT_ARCHIVES_SKIPPED",
                "skipped": True,
                "skip_reason": "TEST_ONLY skip",
            }
        )
        .model_dump_json()
    )
    public = public_holdout(tmp_path, protocol_path)
    assert public["completeness"] == "OPERATOR_SKIPPED"
    assert public["empirical_acceptance"] is False
    assert public["live_unlocked"] is False
    assert public["backtest_eligible"] is False
    assert public["dispatch"] == "NOT_ATTEMPTED"
