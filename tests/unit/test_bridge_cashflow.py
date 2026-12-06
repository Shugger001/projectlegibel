from datetime import timedelta
from decimal import Decimal

import pytest

from services.mt5_bridge.cashflow import review
from services.mt5_bridge.inventory import DealEvidence, Inventory, OrderEvidence
from tests.market_helpers import NOW
from tests.unit.test_mt5_bridge import observation

BASELINE = NOW - timedelta(hours=1)


def evidence():
    opening = NOW - timedelta(seconds=20)
    closing = NOW - timedelta(seconds=10)
    orders = tuple(
        OrderEvidence(
            ticket=ticket,
            position_id=50,
            symbol="TEST_ONLY",
            type_code=side,
            state_code=4,
            volume_initial=Decimal("0.1"),
            volume_current=Decimal(0),
            setup_at=at - timedelta(seconds=1),
            done_at=at,
        )
        for ticket, side, at in [(10, 0, opening), (11, 1, closing)]
    )
    deals = tuple(
        DealEvidence(
            ticket=ticket,
            order_id=order,
            position_id=50,
            symbol="TEST_ONLY",
            type_code=side,
            entry_code=entry,
            volume=Decimal("0.1"),
            price=Decimal("1.1"),
            profit=Decimal(profit),
            commission=Decimal("-0.1"),
            swap=Decimal(swap),
            fee=Decimal("-0.01"),
            occurred_at=at,
        )
        for ticket, order, side, entry, profit, swap, at in [
            (20, 10, 0, 0, "0", "0", opening),
            (21, 11, 1, 1, "10", "-0.1", closing),
        ]
    )
    return Inventory(
        login=101,
        server="TEST_ONLY",
        company="TEST_ONLY",
        window_start=NOW - timedelta(days=1),
        window_end=NOW,
        captured_at=NOW,
        active_orders=(),
        history_orders=orders,
        deals=deals,
        positions=(),
    )


def check(inv, balance="1009.68", baseline=BASELINE):
    obs = observation()
    obs = obs.model_copy(
        update={"account": obs.account.model_copy(update={"balance": Decimal(balance)})}
    )
    return review(Decimal(1000), baseline, obs, inv)


def test_flat_round_trip_accounts_for_profit_commission_swap_and_fee_exactly():
    result = check(evidence())
    assert result["state"] == "CASHFLOW_MATCH"
    assert result["cashflow"]["expected_balance"] == "1009.68"
    assert result["cashflow"]["difference"] == "0.00"
    assert result["cashflow"]["trade_profit"] == "10"
    assert result["cashflow"]["commission"] == "-0.2"


def test_balance_operation_is_not_trade_profit_and_mismatch_is_explicit():
    inv = evidence()
    cash = DealEvidence(
        ticket=22,
        order_id=0,
        position_id=0,
        symbol="",
        type_code=2,
        entry_code=0,
        volume=Decimal(0),
        price=Decimal(0),
        profit=Decimal(50),
        commission=Decimal(0),
        swap=Decimal(0),
        fee=Decimal(0),
        occurred_at=NOW - timedelta(seconds=5),
    )
    inv = inv.model_copy(update={"deals": (*inv.deals, cash)})
    result = check(inv, "1059.68")
    assert result["state"] == "CASHFLOW_MATCH"
    assert (
        result["cashflow"]["balance_operations"] == "50"
        and result["cashflow"]["trade_profit"] == "10"
    )
    assert check(inv, "1059.69")["state"] == "BALANCE_MISMATCH"
    assert check(inv, "1059.69")["cashflow"]["difference"] == "0.01"


@pytest.mark.parametrize(
    "kind,state",
    [
        ("missing_order", "ORDER_LINK_REQUIRES_REVIEW"),
        ("volume", "ORDER_VOLUME_REQUIRES_REVIEW"),
        ("credit", "UNSUPPORTED_DEAL_REQUIRES_REVIEW"),
        ("reverse", "UNSUPPORTED_DEAL_REQUIRES_REVIEW"),
        ("position", "POSITION_LINEAGE_REQUIRES_REVIEW"),
        ("state", "ORDER_STATE_REQUIRES_REVIEW"),
        ("gap", "COVERAGE_GAP"),
        ("unaligned", "AWAITING_ALIGNED_EVIDENCE"),
        ("boundary", "BOUNDARY_ACTIVITY_REQUIRES_REVIEW"),
        ("side", "ORDER_LINK_REQUIRES_REVIEW"),
    ],
)
def test_incomplete_or_unsupported_evidence_cannot_produce_totals(kind, state):
    inv = evidence()
    baseline = BASELINE
    if kind == "missing_order":
        inv = inv.model_copy(update={"history_orders": inv.history_orders[:1]})
    elif kind == "volume":
        inv = inv.model_copy(
            update={
                "history_orders": (
                    inv.history_orders[0].model_copy(update={"volume_initial": Decimal("0.2")}),
                    inv.history_orders[1],
                )
            }
        )
    elif kind == "credit":
        inv = inv.model_copy(
            update={"deals": (inv.deals[0].model_copy(update={"type_code": 3}), inv.deals[1])}
        )
    elif kind == "reverse":
        inv = inv.model_copy(
            update={"deals": (inv.deals[0].model_copy(update={"entry_code": 2}), inv.deals[1])}
        )
    elif kind == "position":
        inv = inv.model_copy(
            update={"deals": inv.deals[:1], "history_orders": inv.history_orders[:1]}
        )
    elif kind == "state":
        inv = inv.model_copy(
            update={
                "history_orders": (
                    inv.history_orders[0].model_copy(update={"state_code": 3}),
                    inv.history_orders[1],
                )
            }
        )
    elif kind == "gap":
        inv = inv.model_copy(update={"window_start": BASELINE + timedelta(seconds=1)})
    elif kind == "unaligned":
        inv = inv.model_copy(update={"captured_at": NOW - timedelta(seconds=3)})
    elif kind == "boundary":
        baseline = inv.deals[0].occurred_at - timedelta(seconds=1)
    elif kind == "side":
        inv = inv.model_copy(
            update={
                "history_orders": (
                    inv.history_orders[0].model_copy(update={"type_code": 1}),
                    inv.history_orders[1],
                )
            }
        )
    result = check(inv, baseline=baseline)
    assert result == {"state": state, "cashflow": None}


def test_partial_fills_preserve_exact_volume_conservation():
    inv = evidence()
    first = inv.deals[0]
    part1 = first.model_copy(
        update={"volume": Decimal("0.06"), "commission": Decimal("-0.06"), "fee": Decimal("-0.006")}
    )
    part2 = first.model_copy(
        update={
            "ticket": 23,
            "volume": Decimal("0.04"),
            "commission": Decimal("-0.04"),
            "fee": Decimal("-0.004"),
            "occurred_at": first.occurred_at + timedelta(seconds=1),
        }
    )
    orders = (
        inv.history_orders[0].model_copy(update={"done_at": part2.occurred_at}),
        inv.history_orders[1],
    )
    inv = inv.model_copy(update={"deals": (part1, part2, inv.deals[1]), "history_orders": orders})
    assert check(inv)["state"] == "CASHFLOW_MATCH"
