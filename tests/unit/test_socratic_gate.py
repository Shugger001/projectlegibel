from datetime import UTC, datetime
from uuid import uuid4

from services.research.socratic_gate import grade, inspect, record, snapshot

NOW = datetime(2026, 12, 15, 17, 0, tzinfo=UTC)

PASSING = {
    "thesis": "London open failed a prior session high on the bid",
    "invalidation": "A close back above that high on the next M5 bar",
    "max_loss": "12.50 in account currency if the stop is hit",
    "calendar": "missing",
    "mode": "live locked",
}


def test_passing_answers_still_cannot_trade():
    result = grade(PASSING)
    assert result["status"] == "PASSED"
    assert result["execution_eligible"] is False
    assert result["live_unlocked"] is False
    assert result["passing_unlocks_live"] is False
    assert result["dispatch"] == "NOT_ATTEMPTED"


def test_live_or_armed_mode_fails():
    failed = grade({**PASSING, "mode": "alpaca"})
    assert failed["status"] == "FAILED"
    assert "SOCRATIC_MODE_MUST_REMAIN_LOCKED" in failed["reason_codes"]
    assert failed["execution_eligible"] is False


def test_record_and_inspect_round_trip(tmp_path):
    command_id = uuid4()
    assert inspect(tmp_path, command_id)["status"] == "INCOMPLETE"
    stored = record(tmp_path, command_id, PASSING, now=NOW)
    assert stored["status"] == "PASSED"
    assert inspect(tmp_path, command_id)["status"] == "PASSED"
    snap = snapshot(tmp_path)
    assert snap["latest"]["status"] == "PASSED"
    assert snap["execution_eligible"] is False
    assert snap["live_unlocked"] is False
