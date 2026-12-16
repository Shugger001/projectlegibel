import json

from services.market_data.evidence_needed import NEEDED_FIELDS, public_needed


def record(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "state": "HISTORICAL_EVIDENCE_REQUIRED",
        "symbols": ["EURUSD"],
        "current_pages_are_historical_proof": False,
        "backtest_eligible": False,
        "execution_eligible": False,
        **{key: None for key in NEEDED_FIELDS},
    }
    payload.update(overrides)
    return payload


def test_public_needed_keeps_null_fields_missing(tmp_path):
    empty = public_needed(tmp_path / "missing")
    assert empty["status"] == "NO_STORED_RECORD"
    assert empty["empirical_acceptance"] is False
    folder = tmp_path / "ticks"
    folder.mkdir()
    (folder / "october-2026.evidence-needed.json").write_text(json.dumps(record()))
    report = public_needed(folder)
    assert report["status"] == "HISTORICAL_EVIDENCE_REQUIRED"
    assert report["files"][0]["missing_count"] == len(NEEDED_FIELDS)
    assert report["files"][0]["current_pages_are_historical_proof"] is False
    assert report["backtest_eligible"] is False
    assert report["live_unlocked"] is False


def test_public_needed_rejects_help_pages_as_proof(tmp_path):
    folder = tmp_path / "ticks"
    folder.mkdir()
    (folder / "october-2026.evidence-needed.json").write_text(
        json.dumps(record(current_pages_are_historical_proof=True))
    )
    report = public_needed(folder)
    assert report["status"] == "EVIDENCE_RECORD_UNUSABLE"
    assert report["execution_eligible"] is False
    assert report["empirical_acceptance"] is False
