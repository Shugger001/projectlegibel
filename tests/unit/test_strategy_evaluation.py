from decimal import Decimal as D

from services.backtesting.evaluation import from_trades, locked_report
from tests.unit.test_backtest_accounting import trade


def test_empty_holdout_is_not_computed_and_not_broker_verified():
    report = from_trades(
        (), initial_balance=D("100"), account_currency="USD", sample_kind="HOLDOUT"
    )
    assert report["status"] == "NOT_COMPUTED"
    assert report["broker_verified"] is False
    assert report["statistical_significance"] == "NOT_CLAIMED"
    assert report["execution_eligible"] is False
    assert locked_report(sample_kind="LIVE")["status"] == "NOT_COMPUTED"


def test_in_sample_metrics_remain_simulated():
    first = trade()
    second = trade(end_bid="1.1000", end_ask="1.1002", start=first.closed_at)
    report = from_trades(
        (first, second),
        initial_balance=D("100"),
        account_currency="USD",
        sample_kind="IN_SAMPLE",
    )
    assert report["sample_kind"] == "IN_SAMPLE"
    assert report["broker_verified"] is False
    assert report["performance"]["trade_count"] == 2
    assert report["performance"]["consecutive_losses"] >= 0
    assert report["empirical_acceptance"] is False
