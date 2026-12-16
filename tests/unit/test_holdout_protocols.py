import json

from services.market_data.holdout_protocols import public_protocols


def protocol(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "status": "AWAITING_SOURCE_TICKS",
        "symbol": "EURUSD",
        "timeframe": "M5",
        "holdout_start_utc": "2026-11-08T00:00:00Z",
        "holdout_end_exclusive_utc": "2026-11-14T00:00:00Z",
        "required_daily_archives": ["Exness_EURUSD_2026_11_08.zip"],
    }
    payload.update(overrides)
    return payload


def test_public_protocols_cannot_accept_results(tmp_path):
    empty = public_protocols(tmp_path / "missing")
    assert empty["status"] == "NO_STORED_PROTOCOL"
    assert empty["empirical_acceptance"] is False
    folder = tmp_path / "ticks"
    folder.mkdir()
    (folder / "november-2026-week2-m5-holdout-protocol.json").write_text(
        json.dumps(protocol())
    )
    report = public_protocols(folder)
    assert report["status"] == "HOLDOUT_PROTOCOLS_FROZEN"
    assert report["files"][0]["required_archive_count"] == 1
    assert report["live_unlocked"] is False
    (folder / "november-2026-m5-holdout-protocol.json").write_text(
        json.dumps(protocol(status="CONDITIONAL_HOLDOUT", outcomes={"CANDIDATE": 1}))
    )
    blocked = public_protocols(folder)
    assert blocked["status"] == "PROTOCOL_UNUSABLE"
    assert blocked["backtest_eligible"] is False
    assert blocked["execution_eligible"] is False
