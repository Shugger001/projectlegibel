import json
import sqlite3
from datetime import timedelta
from decimal import Decimal

import pytest

from services.mt5_bridge.history_coverage import CoverageError, combine
from services.mt5_bridge.inventory import DealEvidence
from services.mt5_bridge.review_log import record_review
from tests.market_helpers import NOW
from tests.unit.test_bridge_baseline import save, seed, status
from tests.unit.test_bridge_inventory import InventoryTerminal
from tests.unit.test_bridge_transport import pairing
from tests.unit.test_mt5_bridge import profile
from windows.mt5_execution_bridge.inventory import capture


def snapshot(start, end, deals=()):
    raw = capture(InventoryTerminal(), profile(), clock=lambda: NOW)
    # Internal TEST_ONLY evidence windows use the same validated 24-hour wire shape.
    return raw.model_copy(
        update={"window_start": start, "window_end": end, "captured_at": end, "deals": deals}
    )


def cash(ticket, at, profit="10"):
    return DealEvidence(
        ticket=ticket,
        order_id=0,
        position_id=0,
        symbol="",
        type_code=2,
        entry_code=0,
        volume=Decimal(0),
        price=Decimal(0),
        profit=Decimal(profit),
        commission=Decimal(0),
        swap=Decimal(0),
        fee=Decimal(0),
        occurred_at=at,
    )


def test_overlapping_windows_cover_baseline_beyond_latest_day_without_double_counting():
    deal = cash(1, NOW + timedelta(hours=2))
    old = snapshot(NOW - timedelta(hours=1), NOW + timedelta(hours=20), (deal,))
    latest = snapshot(NOW + timedelta(hours=1), NOW + timedelta(hours=25), (deal,))
    result = combine(NOW, latest, [old])
    assert result.window_start == NOW and result.window_end == latest.window_end
    assert result.deals == (deal,)
    assert len(latest.deals) == 1 and latest.window_start > NOW  # Wire evidence is not rewritten.


def test_nested_windows_do_not_create_false_gaps():
    long = snapshot(NOW - timedelta(hours=1), NOW + timedelta(hours=20))
    nested = snapshot(NOW + timedelta(hours=2), NOW + timedelta(hours=3))
    latest = snapshot(NOW + timedelta(hours=1), NOW + timedelta(hours=25))
    assert combine(NOW, latest, [nested, long]).window_end == latest.window_end


@pytest.mark.parametrize(
    "kind,code",
    [
        ("gap", "COVERAGE_GAP"),
        ("revision", "HISTORY_REVISION_REQUIRES_REVIEW"),
        ("missing", "HISTORY_RECORD_DISAPPEARED"),
        ("identity", "HISTORY_ARCHIVE_IDENTITY_MISMATCH"),
        ("future", "HISTORY_CLOCK_ORDER_REQUIRES_REVIEW"),
        ("limit", "HISTORY_ARCHIVE_LIMIT"),
    ],
)
def test_gaps_revisions_omissions_and_wrong_sources_never_become_coverage(kind, code):
    deal = cash(1, NOW + timedelta(hours=2))
    old = snapshot(NOW - timedelta(hours=1), NOW + timedelta(hours=20), (deal,))
    latest = snapshot(NOW + timedelta(hours=1), NOW + timedelta(hours=25), (deal,))
    if kind == "gap":
        old = snapshot(NOW - timedelta(hours=1), NOW + timedelta(minutes=30))
    elif kind == "revision":
        latest = latest.model_copy(update={"deals": (cash(1, deal.occurred_at, "11"),)})
    elif kind == "missing":
        latest = latest.model_copy(update={"deals": ()})
    elif kind == "identity":
        old = old.model_copy(update={"login": 202})
    elif kind == "future":
        old = snapshot(NOW + timedelta(hours=2), NOW + timedelta(hours=26), (deal,))
    else:
        latest = snapshot(NOW + timedelta(days=30), NOW + timedelta(days=31))
    with pytest.raises(CoverageError) as exc:
        combine(NOW, latest, [old])
    assert exc.value.code == code


def test_authenticated_archive_extends_real_status_without_resetting_baseline(tmp_path):
    seed(tmp_path)
    baseline = save(tmp_path)
    first = NOW + timedelta(seconds=1)
    seed(tmp_path, first)
    assert record_review(tmp_path, pairing(), first)
    middle = NOW + timedelta(hours=20)
    seed(tmp_path, middle)
    assert record_review(tmp_path, pairing(), middle)
    later = NOW + timedelta(hours=25)
    seed(tmp_path, later)
    result = status(tmp_path, later)
    assert result["state"] == "NO_ACTIVITY_MATCH"
    assert result["coverage"]["state"] == "CONTIGUOUS_ARCHIVE"
    assert result["reconciliation"] == "UNVERIFIED" and result["execution_eligible"] is False
    assert json.loads((tmp_path / "baseline.json").read_bytes())["baseline"]["baseline_id"] == str(
        baseline.baseline_id
    )
    with sqlite3.connect(tmp_path / "reviews.sqlite") as db:
        db.execute("UPDATE reviews SET body='{}' WHERE seq=1")
    result = status(tmp_path, later)
    assert result["state"] == "HISTORY_ARCHIVE_UNAVAILABLE" and result["cashflow"] is None


def test_deal_reported_late_inside_previously_complete_window_requires_review():
    old = snapshot(NOW - timedelta(hours=1), NOW + timedelta(hours=20))
    latest = snapshot(
        NOW + timedelta(hours=1), NOW + timedelta(hours=25), (cash(1, NOW + timedelta(hours=2)),)
    )
    with pytest.raises(CoverageError) as exc:
        combine(NOW, latest, [old])
    assert exc.value.code == "HISTORY_LATE_RECORD_REQUIRES_REVIEW"


def test_orders_cannot_silently_change_between_overlapping_windows():
    from tests.unit.test_bridge_cashflow import evidence

    original = evidence()
    old = original.model_copy(
        update={"window_start": NOW - timedelta(days=1), "window_end": NOW, "captured_at": NOW}
    )
    revised = old.model_copy(
        update={
            "window_start": NOW - timedelta(hours=23),
            "window_end": NOW + timedelta(hours=1),
            "captured_at": NOW + timedelta(hours=1),
            "history_orders": (
                old.history_orders[0].model_copy(update={"volume_initial": Decimal("0.2")}),
                old.history_orders[1],
            ),
        }
    )
    with pytest.raises(CoverageError) as exc:
        combine(NOW - timedelta(hours=1), revised, [old])
    assert exc.value.code == "HISTORY_REVISION_REQUIRES_REVIEW"


def test_deal_aging_out_of_latest_download_is_retained_not_treated_as_missing():
    deal = cash(1, NOW + timedelta(minutes=30))
    old = snapshot(NOW - timedelta(hours=1), NOW + timedelta(hours=20), (deal,))
    latest = snapshot(NOW + timedelta(hours=1), NOW + timedelta(hours=25))
    assert combine(NOW, latest, [old]).deals == (deal,)


def test_archived_cashflow_still_accounts_for_balance_after_it_ages_out(tmp_path):
    from services.mt5_bridge.inventory import InventoryReport, signature

    seed(tmp_path)
    save(tmp_path)
    first = NOW + timedelta(seconds=1)
    seed(tmp_path, first)
    record_review(tmp_path, pairing(), first)
    middle = NOW + timedelta(hours=20)
    seed(tmp_path, middle, balance=1010.0)
    with sqlite3.connect(tmp_path / "inventory.sqlite") as db:
        raw = db.execute("SELECT body FROM latest WHERE slot=1").fetchone()[0]
        report = InventoryReport.model_validate_json(raw)
        payload = report.payload.model_copy(
            update={"deals": (cash(101, NOW + timedelta(minutes=30)),)}
        )
        report = report.model_copy(update={"payload": payload})
        report = report.model_copy(update={"signature": signature(report, pairing())})
        db.execute("UPDATE latest SET body=? WHERE slot=1", (report.model_dump_json(),))
    assert record_review(tmp_path, pairing(), middle)
    later = NOW + timedelta(hours=25)
    seed(tmp_path, later, balance=1010.0)
    result = status(tmp_path, later)
    assert result["state"] == "CASHFLOW_MATCH"
    assert result["cashflow"]["balance_operations"] == "10"
    assert result["cashflow"]["deal_count"] == 1 and Decimal(result["cashflow"]["difference"]) == 0
    assert result["reconciliation"] == "UNVERIFIED" and result["execution_eligible"] is False
