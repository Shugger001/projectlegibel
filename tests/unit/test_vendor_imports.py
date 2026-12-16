import json

from services.market_data.vendor_imports import public_imports


def test_public_imports_omit_pnl_and_cannot_unlock(tmp_path):
    empty = public_imports(tmp_path / "missing")
    assert empty["status"] == "NO_STORED_IMPORT"
    folder = tmp_path / "ticks"
    folder.mkdir()
    (folder / "vibe-trading-november-holdout-import.json").write_text(
        json.dumps(
            {
                "universe": "EURUSD",
                "data_as_of": "2026-11-06",
                "content": "net P&L USD -151",
                "evidence": [{"result": {"actual_fills_verified": 0, "net_pnl_usd": "-151"}}],
            }
        )
    )
    report = public_imports(folder)
    assert report["status"] == "VENDOR_IMPORT_NOT_ACCEPTED"
    assert report["files"][0]["actual_fills_verified"] is False
    assert all("content" not in item for item in report["files"])
    assert all("net_pnl" not in item for item in report["files"])
    assert report["live_unlocked"] is False
    (folder / "bad-holdout-import.json").write_text(
        json.dumps(
            {
                "universe": "EURUSD",
                "data_as_of": "2026-11-06",
                "evidence": [{"result": {"actual_fills_verified": 4}}],
            }
        )
    )
    blocked = public_imports(folder)
    assert blocked["status"] == "VENDOR_IMPORT_UNUSABLE"
    assert blocked["empirical_acceptance"] is False
