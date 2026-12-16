import json

from services.market_data.broker_notes import public_notes


def test_public_notes_do_not_copy_costs_or_unlock(tmp_path):
    empty = public_notes(tmp_path / "missing")
    assert empty["status"] == "NO_STORED_NOTE"
    folder = tmp_path / "ticks"
    (folder / "current-reference").mkdir(parents=True)
    (folder / "support").mkdir()
    (folder / "current-reference" / "reference.json").write_text(
        json.dumps(
            {
                "state": "CURRENT_SCREENSHOT_REFERENCE_ONLY",
                "actual_user_account_category_independently_verified": False,
                "historical_applicability": "UNVERIFIED",
                "visible_symbols": {"EURUSDm": {"commission_display_per_lot_side": "$0"}},
                "images": [{"sha256": "a" * 64}],
                "backtest_eligible": False,
                "execution_eligible": False,
            }
        )
    )
    report = public_notes(folder)
    assert report["status"] == "CURRENT_NOTES_NOT_HISTORICAL"
    assert report["files"][0]["account_category_verified"] is False
    assert report["files"][0]["image_count"] == 1
    assert all("commission" not in item for item in report["files"])
    assert report["historical_applicability"] == "UNVERIFIED"
    assert report["live_unlocked"] is False
    (folder / "support" / "pending.json").write_text(
        json.dumps(
            {
                "state": "BROKER_REPLY_PENDING",
                "historical_specs_confirmed": True,
                "execution_eligible": False,
            }
        )
    )
    blocked = public_notes(folder)
    assert blocked["status"] == "NOTE_UNUSABLE"
    assert blocked["empirical_acceptance"] is False
