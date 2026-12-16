import json

from services.market_data.holdout_results import public_results


def test_public_results_omit_pnl_and_cannot_unlock(tmp_path):
    empty = public_results(tmp_path / "missing")
    assert empty["status"] == "NO_STORED_RESULT"
    folder = tmp_path / "ticks"
    folder.mkdir()
    (folder / "november-2026-m5-holdout-result.json").write_text(
        json.dumps(
            {
                "status": "CONDITIONAL_HOLDOUT",
                "actual_fills_verified": 0,
                "source_ticks": 10,
                "sessions": ["2026-11-02"],
                "scenarios": [{"net_pnl_usd": "-151", "trades": 49}],
            }
        )
    )
    report = public_results(folder)
    assert report["status"] == "CONDITIONAL_HOLDOUT_NOT_ACCEPTED"
    assert report["files"][0]["session_count"] == 1
    assert report["files"][0]["scenario_count"] == 1
    assert report["files"][0]["actual_fills_verified"] is False
    assert all("scenarios" not in item for item in report["files"])
    assert all("net_pnl" not in item for item in report["files"])
    assert report["live_unlocked"] is False
    (folder / "bad-m5-holdout-result.json").write_text(
        json.dumps(
            {
                "status": "CONDITIONAL_HOLDOUT",
                "actual_fills_verified": 4,
                "source_ticks": 10,
                "sessions": ["2026-11-02"],
                "scenarios": [],
            }
        )
    )
    blocked = public_results(folder)
    assert blocked["status"] == "RESULT_UNUSABLE"
    assert blocked["empirical_acceptance"] is False
