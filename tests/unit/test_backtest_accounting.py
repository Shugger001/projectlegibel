from datetime import timedelta
from decimal import Decimal as D

import pytest

from services.backtesting.accounting import ContractEconomics, settle_trade, summarize
from tests.market_helpers import START

ECONOMICS = ContractEconomics("USD", D(".0001"), D("10"), D("3"), D(".5"), "TEST_ONLY")


def trade(side="BUY", end_bid="1.1010", end_ask="1.1012", start=START):
    return settle_trade(
        side=side,
        opened_at=start,
        closed_at=start + timedelta(minutes=1),
        lots=D(".1"),
        entry_bid=D("1.1000"),
        entry_ask=D("1.1002"),
        exit_bid=D(end_bid),
        exit_ask=D(end_ask),
        entry_slippage=D(".0001"),
        exit_slippage=D(".0001"),
        economics=ECONOMICS,
        exit_reason="TEST_ONLY",
    )


def test_buy_costs_are_charged_once_on_both_sides():
    result = trade()
    assert result.entry == D("1.1003") and result.exit == D("1.1009")
    assert result.gross_profit == D("6")
    assert result.commission == D("1.6")
    assert result.net_profit == D("4.4")
    assert result.execution_eligible is False


def test_sell_uses_bid_entry_ask_exit_and_adverse_slippage():
    result = trade("SELL", "1.0990", "1.0992")
    assert result.entry == D("1.0999") and result.exit == D("1.0993")
    assert result.net_profit == D("4.4")


def test_flat_quotes_lose_spread_slippage_and_fees():
    assert trade(end_bid="1.1000", end_ask="1.1002").net_profit == D("-5.6")


def test_metrics_use_net_results_and_report_closed_equity_drawdown():
    first = trade()
    second = trade(end_bid="1.1000", end_ask="1.1002", start=first.closed_at)
    report = summarize((first, second), initial_balance=D("100"), account_currency="USD")
    assert report.net_profit == D("-1.2")
    assert report.total_commission == D("3.2")
    assert report.win_rate == D(".5") and report.expectancy == D("-.6")
    assert report.profit_factor == D("4.4") / D("5.6")
    assert report.maximum_closed_equity_drawdown == D("5.6") / D("104.4")
    assert report.consecutive_losses == 1
    assert report.average_win == D("4.4")
    assert report.average_loss == D("5.6")
    assert report.execution_eligible is False


def test_empty_and_no_losses_do_not_invent_profit_factor():
    empty = summarize((), initial_balance=D("100"), account_currency="USD")
    assert empty.win_rate is empty.expectancy is empty.profit_factor is None
    assert empty.ending_balance == D("100")
    assert (
        summarize((trade(),), initial_balance=D("100"), account_currency="USD").profit_factor
        is None
    )


def test_overlap_and_currency_mixing_are_rejected():
    with pytest.raises(ValueError, match="nonoverlapping"):
        summarize((trade(), trade()), initial_balance=D("100"), account_currency="USD")
    with pytest.raises(ValueError, match="currencies"):
        summarize((trade(),), initial_balance=D("100"), account_currency="EUR")


@pytest.mark.parametrize("value", [D("NaN"), D("Infinity"), D("-1"), D("0"), 0.1])
def test_invalid_contract_economics_are_rejected(value):
    with pytest.raises(ValueError):
        ContractEconomics("USD", value, D("10"), D("3"), D("0"), "TEST_ONLY")


def test_crossed_quotes_are_rejected():
    with pytest.raises(ValueError, match="Crossed"):
        trade(end_bid="1.2", end_ask="1.1")
