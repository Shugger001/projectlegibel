import json

from services.market_data.quote_audits import public_audits


def audit(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "status": "CONDITIONAL_ENTRY_QUOTE_AUDIT",
        "counts": {"OBSERVED_QUOTE_WITHIN_BRACKET": 2},
        "actual_orders": 0,
    }
    payload.update(overrides)
    return payload


def test_public_audits_are_not_verified_fills(tmp_path):
    empty = public_audits(tmp_path / "missing")
    assert empty["status"] == "NO_STORED_AUDIT"
    assert empty["actual_fills_verified"] is False
    folder = tmp_path / "ticks"
    folder.mkdir()
    (folder / "october-2026-m5-entry-quote-audit.json").write_text(json.dumps(audit()))
    (folder / "october-2026-m5-conditional-fill-simulation.json").write_text(
        json.dumps(
            {
                "status": "CONDITIONAL_QUOTE_FILL_SIMULATION",
                "actual_orders": 0,
                "scenarios": [{"trade_count": 3, "net_pnl_usd_per_lot": "418.00"}],
            }
        )
    )
    report = public_audits(folder)
    assert report["status"] == "CONDITIONAL_QUOTE_AUDITS"
    assert report["file_count"] == 2
    assert all(item["actual_orders"] == 0 for item in report["files"])
    assert all("net_pnl_usd_per_lot" not in item for item in report["files"])
    assert report["reconciliation"] == "UNVERIFIED"
    assert report["live_unlocked"] is False
    (folder / "october-2026-m5-tick-exit-audit.json").write_text(
        json.dumps(audit(status="CONDITIONAL_TICK_EXIT_AUDIT", actual_orders=1))
    )
    blocked = public_audits(folder)
    assert blocked["status"] == "AUDIT_UNUSABLE"
    assert blocked["actual_fills_verified"] is False
    assert blocked["execution_eligible"] is False
