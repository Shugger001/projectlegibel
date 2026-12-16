import json

from services.market_data.session_selection import public_sessions


def selection(*, complete: bool = True) -> dict[str, object]:
    return {
        "selection_rule": "Full sessions. No performance-based selection.",
        "jointly_complete_sessions": int(complete),
        "sessions": [{"start": "2026-10-05T21:00:00+00:00", "jointly_complete": complete}],
        "backtest_eligible": False,
    }


def test_public_sessions_do_not_fill_gaps_or_unlock(tmp_path):
    empty = public_sessions(tmp_path / "missing")
    assert empty["status"] == "NO_STORED_SELECTION"
    assert empty["empirical_acceptance"] is False
    folder = tmp_path / "ticks"
    folder.mkdir()
    (folder / "october-2026-m5-session-selection.json").write_text(json.dumps(selection()))
    report = public_sessions(folder)
    assert report["status"] == "SESSION_SELECTION_STORED"
    assert report["files"][0]["jointly_complete_sessions"] == 1
    assert report["files"][0]["incomplete_sessions"] == 0
    assert report["backtest_eligible"] is False
    assert report["live_unlocked"] is False
    (folder / "bad-session-selection.json").write_text(
        json.dumps({**selection(), "jointly_complete_sessions": 9, "backtest_eligible": False})
    )
    blocked = public_sessions(folder)
    assert blocked["status"] == "SELECTION_UNUSABLE"
    assert blocked["execution_eligible"] is False
