import json

from services.market_data.replay_preflight import public_preflight


def preflight(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "tick_size": "0.00001",
        "sessions": 6,
        "checks": {
            "EURUSD": {
                "candles": 1728,
                "candles_missing_availability": 1728,
                "off_grid_prices": 494,
                "candles_with_off_grid_prices": 409,
                "maximum_price_distance_to_tick_grid": "1E-16",
            }
        },
    }
    payload.update(overrides)
    return payload


def test_public_preflight_cannot_grant_availability(tmp_path):
    empty = public_preflight(tmp_path / "missing")
    assert empty["status"] == "NO_STORED_PREFLIGHT"
    assert empty["availability"] == "UNVERIFIED"
    folder = tmp_path / "ticks"
    folder.mkdir()
    (folder / "october-2026-m5-replay-preflight.json").write_text(json.dumps(preflight()))
    report = public_preflight(folder)
    assert report["status"] == "PREFLIGHT_REVIEW_REQUIRED"
    assert report["files"][0]["candles_missing_availability"] == 1728
    assert report["availability"] == "UNVERIFIED"
    assert report["backtest_eligible"] is False
    assert report["live_unlocked"] is False
    (folder / "bad-replay-preflight.json").write_text(
        json.dumps(preflight(backtest_eligible=True))
    )
    blocked = public_preflight(folder)
    assert blocked["status"] == "PREFLIGHT_UNUSABLE"
    assert blocked["execution_eligible"] is False
