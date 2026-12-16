import json

from services.market_data.historical_contracts import public_contracts


def test_public_contracts_omit_pnl_and_cannot_unlock(tmp_path):
    empty = public_contracts(tmp_path / "missing")
    assert empty["status"] == "NO_STORED_CAPTURE"
    folder = tmp_path / "contracts"
    folder.mkdir()
    (folder / "capture.json").write_text(
        json.dumps(
            {
                "state": "MONTH_STATEMENTS_FILED_NOT_FULL_SPECS",
                "historical_applicability": "UNVERIFIED",
                "historical_specs_confirmed": False,
                "backtest_eligible": False,
                "execution_eligible": False,
                "images": [{"name": "screen.png"}],
                "statements": [
                    {
                        "name": "october.pdf",
                        "covers_october_month": True,
                        "covers_november_holdout": False,
                        "eurusd_closed_trades": 0,
                    }
                ],
            }
        )
    )
    report = public_contracts(folder)
    assert report["status"] == "STATEMENTS_FILED_NOT_FULL_SPECS"
    assert report["historical_specs_confirmed"] is False
    assert report["files"][0]["eurusd_closed_trades"] == 0
    assert all("profit" not in item for item in report["files"])
    assert report["live_unlocked"] is False
    (folder / "capture.json").write_text(
        json.dumps(
            {
                "state": "MONTH_STATEMENTS_FILED_NOT_FULL_SPECS",
                "historical_specs_confirmed": True,
                "historical_applicability": "UNVERIFIED",
                "images": [],
                "statements": [{"name": "october.pdf", "profit": "-45.57"}],
            }
        )
    )
    blocked = public_contracts(folder)
    assert blocked["status"] == "CAPTURE_UNUSABLE"
    assert blocked["empirical_acceptance"] is False
