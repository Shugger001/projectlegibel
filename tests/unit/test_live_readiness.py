from pathlib import Path

from services.research.live_readiness import assess

ROOT = Path(__file__).resolve().parents[2]


def test_phase_eleven_never_unlocks_live():
    report = assess(emergency_stop_engaged=True, command_channel_armed=True)
    assert report["status"] == "LIVE_LOCKED"
    assert report["live_unlocked"] is False
    assert report["execution_eligible"] is False
    assert report["command_channel_armed"] is False
    assert "command_channel_must_not_be_armed" in report["outstanding_defects"]
    assert report["framework"]["live_mode_unlock"] is False


def test_skipped_november_holdout_is_not_listed_as_incomplete():
    report = assess(
        emergency_stop_engaged=True,
        holdout_folder=ROOT / ".local/research/exness-ticks",
        holdout_protocol=ROOT / "configs/research/november-15-20-2026-holdout-archives.json",
    )
    assert report["holdout"]["completeness"] == "OPERATOR_SKIPPED"
    assert "holdout_archives_incomplete" not in report["outstanding_defects"]
    assert report["empirical_acceptance"] is False
    assert report["live_unlocked"] is False
