from datetime import timedelta
from decimal import Decimal as D

import pytest
from pydantic import ValidationError

from services.risk_engine.evaluation import evaluate_trade
from services.risk_engine.schemas import PositionRisk, ProposedOrder, RiskConfig
from tests.risk_helpers import inputs


def test_sizing_rounds_down_and_includes_costs_slippage() -> None:
    data = inputs()
    result = evaluate_trade(**data)
    assert result.approved and result.execution_eligible is False
    assert result.volume == D(".77") and result.intended_loss == D("99.33")
    assert result.intended_loss <= data["account"].equity * D(".01")
    assert result.margin_required == D(770)


@pytest.mark.parametrize(
    "missing", ["account", "contract", "market", "positions", "news", "strategy", "losses"]
)
def test_missing_dependencies_fail_closed(missing: str) -> None:
    data = inputs()
    data[missing] = None
    assert not evaluate_trade(**data).approved


@pytest.mark.parametrize(
    "kind",
    [
        "kill",
        "duplicate",
        "mode",
        "expired",
        "stale_quote",
        "stale_account",
        "future_quote",
        "news",
        "unprotected",
        "unvalidated",
        "conversion",
        "stop",
        "slippage",
        "spread",
        "margin",
        "volume",
        "price_grid",
    ],
)
def test_unsafe_orders_rejected(kind: str) -> None:
    data = inputs()
    if kind == "kill":
        data["killed"] = True
    if kind == "duplicate":
        data["duplicate"] = True
    if kind == "mode":
        data["runtime_mode"] = "LIVE_ENABLED"
    if kind == "expired":
        data["order"] = data["order"].model_copy(update={"expires_at": data["now"]})
    if kind == "stale_quote":
        data["market"] = data["market"].model_copy(
            update={"observed_at": data["now"] - timedelta(seconds=3)}
        )
    if kind == "stale_account":
        data["account"] = data["account"].model_copy(
            update={"observed_at": data["now"] - timedelta(seconds=11)}
        )
    if kind == "future_quote":
        data["market"] = data["market"].model_copy(
            update={"available_at": data["now"] + timedelta(seconds=1)}
        )
    if kind == "news":
        data["news"] = data["news"].model_copy(update={"restricted": True})
    if kind == "unprotected":
        data["positions"] = data["positions"].model_copy(
            update={
                "positions": (
                    PositionRisk(position_id="TEST", intended_loss_account_currency=D(100)),
                )
            }
        )
    if kind == "unvalidated":
        data["strategy"] = data["strategy"].model_copy(update={"model_approved": False})
    if kind == "conversion":
        data["contract"] = data["contract"].model_copy(update={"tick_value_currency": "EUR"})
    if kind == "stop":
        data["order"] = data["order"].model_copy(update={"stop_loss": None})
    if kind == "slippage":
        data["order"] = data["order"].model_copy(update={"entry_price": D("1.1005")})
    if kind == "spread":
        data["config"] = data["config"].model_copy(update={"max_spread_ticks": 10})
    if kind == "margin":
        data["account"] = data["account"].model_copy(update={"free_margin": D(1)})
    if kind == "volume":
        data["contract"] = data["contract"].model_copy(update={"volume_min": D(1)})
    if kind == "price_grid":
        data["order"] = data["order"].model_copy(update={"stop_loss": D("1.099001")})
    assert not evaluate_trade(**data).approved


def test_daily_loss_and_drawdown_are_independent_and_latched() -> None:
    for changes, code in [
        ({"daily_latched": True}, "DAILY_LOSS_LIMIT"),
        ({"drawdown_latched": True}, "DRAWDOWN_LIMIT"),
        ({"opening_equity": D(10400)}, "DAILY_LOSS_LIMIT"),
        ({"peak_adjusted_equity": D(12000)}, "DRAWDOWN_LIMIT"),
    ]:
        data = inputs()
        data["losses"] = data["losses"].model_copy(update=changes)
        result = evaluate_trade(**data)
        assert not result.approved and code in result.reason_codes


def test_cashflows_do_not_become_profit_or_loss() -> None:
    data = inputs()
    data["account"] = data["account"].model_copy(
        update={"equity": D(11000), "cumulative_cashflow": D(1000)}
    )
    result = evaluate_trade(**data)
    assert result.approved and result.daily_loss == 0 and result.drawdown_fraction == 0


def test_daily_remaining_capacity_reduces_size() -> None:
    data = inputs()
    data["account"] = data["account"].model_copy(update={"equity": D(9750)})
    result = evaluate_trade(**data)
    assert result.approved and result.intended_loss <= D(50)


def test_reservations_and_exposure_consume_capacity() -> None:
    data = inputs()
    data["reserved_count"] = 1
    assert "CONCURRENT_EXPOSURE_LIMIT" in evaluate_trade(**data).reason_codes
    data = inputs()
    data["reserved_loss"] = D(300)
    assert not evaluate_trade(**data).approved


def test_converted_tick_value_and_sell_sizing() -> None:
    data = inputs()
    data["contract"] = data["contract"].model_copy(
        update={
            "tick_value_currency": "EUR",
            "conversion_rate": D("1.1"),
            "conversion_observed_at": data["now"],
            "conversion_verified": True,
        }
    )
    result = evaluate_trade(**data)
    assert result.approved and result.volume < D(".77")
    data = inputs()
    data["order"] = data["order"].model_copy(
        update={
            "direction": "SELL",
            "entry_price": D("1.1"),
            "stop_loss": D("1.1012"),
            "take_profit": D("1.098"),
        }
    )
    assert evaluate_trade(**data).approved


def test_evidence_and_control_generation_bind_decision_hash() -> None:
    data = inputs()
    first = evaluate_trade(**data)
    data["control_generation"] = 1
    assert first.request_sha256 != evaluate_trade(**data).request_sha256
    data["account"] = data["account"].model_copy(update={"equity": D(9999)})
    assert first.request_sha256 != evaluate_trade(**data).request_sha256


@pytest.mark.parametrize(
    "field,value",
    [("max_risk_fraction", "0.02"), ("daily_loss_fraction", "0.04"), ("max_risk_fraction", "NaN")],
)
def test_risk_limits_cannot_silently_expand(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        RiskConfig.model_validate({field: value})


def test_martingale_and_grid_sizing_are_invalid_contracts() -> None:
    for method in ("MARTINGALE", "GRID", "DOUBLE_AFTER_LOSS"):
        with pytest.raises(ValidationError):
            ProposedOrder.model_validate(inputs()["order"].model_dump() | {"sizing_method": method})


def test_financial_binary_float_input_is_refused() -> None:
    data = inputs()
    with pytest.raises(ValidationError):
        ProposedOrder.model_validate(data["order"].model_dump() | {"entry_price": 1.1002})


def test_old_order_with_future_expiry_is_still_rejected() -> None:
    data = inputs()
    data["order"] = data["order"].model_copy(
        update={"created_at": data["now"] - timedelta(minutes=1)}
    )
    assert "ORDER_STALE" in evaluate_trade(**data).reason_codes


def test_database_failure_never_returns_a_usable_risk_verdict() -> None:
    from unittest.mock import MagicMock

    from services.risk_engine.service import (
        PersistentRiskManager,
        RiskStateUnavailable,
        engage_stop,
    )

    data = inputs()
    engine = MagicMock()
    engine.connect.side_effect = RuntimeError("TEST_ONLY unavailable database")
    with pytest.raises(RiskStateUnavailable):
        PersistentRiskManager(engine, data["config"]).assess(
            data["order"],
            data["account"],
            data["positions"],
            data["market"],
            data["news"],
            data["contract"],
            data["strategy"],
            now=data["now"],
        )
    with pytest.raises(RiskStateUnavailable):
        engage_stop(engine, reason="TEST_ONLY emergency", now=data["now"])


def test_verdict_does_not_outlive_quote_evidence() -> None:
    data = inputs()
    verdict = evaluate_trade(**data)
    assert verdict.approved and verdict.expires_at <= data["market"].observed_at + timedelta(
        seconds=2
    )


def test_verdict_does_not_outlive_currency_conversion_evidence() -> None:
    data = inputs()
    data["contract"] = data["contract"].model_copy(
        update={
            "tick_value_currency": "EUR",
            "conversion_rate": D("1.1"),
            "conversion_verified": True,
            "conversion_observed_at": data["now"] - timedelta(seconds=9),
        }
    )
    verdict = evaluate_trade(**data)
    assert verdict.approved and verdict.expires_at <= data["now"] + timedelta(seconds=1)
