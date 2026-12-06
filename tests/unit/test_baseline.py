from datetime import timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from packages.strategy_interfaces import Strategy
from services.market_data.schemas import OHLC
from services.trading_engine.baseline import BaselineScalper, configuration_hash
from services.trading_engine.schemas import ResearchContext, ResearchSignal, StrategyDecision
from tests.strategy_helpers import configuration, context


@pytest.mark.parametrize("direction", ["BUY", "SELL"])
def test_explainable_candidate_uses_correct_side_and_protective_prices(direction: str) -> None:
    strategy: Strategy[ResearchContext, StrategyDecision] = BaselineScalper(configuration())
    ctx = context(direction)
    decision = strategy.evaluate(ctx)
    assert decision.outcome == "CANDIDATE"
    signal = decision.signal
    assert signal is not None and signal.direction == direction
    assert signal.input_available_at <= signal.decision_at
    assert signal.proposed_entry == (
        ctx.candles[-1].ask.close if direction == "BUY" else ctx.candles[-1].bid.close
    )
    assert (
        (signal.stop_loss < signal.proposed_entry < signal.take_profit)
        if direction == "BUY"
        else (signal.take_profit < signal.proposed_entry < signal.stop_loss)
    )
    assert signal.input_sequences == tuple(range(9, 31))
    assert (
        signal.execution_eligible is False and "NEWS_CLEARANCE_UNAVAILABLE" in signal.restrictions
    )
    assert "historical closing quote" in signal.explanation
    assert signal.maximum_exit_at == signal.decision_at + timedelta(minutes=10)


@pytest.mark.parametrize(
    "overrides",
    [
        {"fast_period": 21},
        {"allowed_symbols": []},
        {"min_atr_fraction": "0.01", "max_atr_fraction": "0.001"},
        {"stop_atr_multiple": "0.1"},
        {"max_spread_to_atr": "NaN"},
        {"maximum_concurrent_positions": 2},
        {"allowed_timeframes": []},
    ],
)
def test_invalid_strategy_configuration(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        configuration(**overrides)


def test_warmup_flat_market_and_no_forced_entries() -> None:
    assert BaselineScalper(configuration()).evaluate(context(count=10)).reason_codes == (
        "WARMUP_INCOMPLETE",
    )
    ctx = context()
    flat = OHLC(
        open=Decimal("1.1"), high=Decimal("1.10002"), low=Decimal("1.09998"), close=Decimal("1.1")
    )
    ask = OHLC.model_validate(
        {
            field: getattr(flat, field) + Decimal("0.000001")
            for field in ("open", "high", "low", "close")
        }
    )
    bars = tuple(c.model_copy(update={"bid": flat, "ask": ask}) for c in ctx.candles)
    decision = BaselineScalper(configuration(min_atr_fraction="0.000001")).evaluate(
        ctx.model_copy(update={"candles": bars})
    )
    assert decision.outcome == "NO_SETUP" and decision.signal is None


def test_no_current_candle_breakout_lookahead() -> None:
    # Increasing the current high cannot change a breakout threshold from prior bars.
    ctx = context()
    last = ctx.candles[-1]
    enlarged = last.model_copy(
        update={
            "bid": last.bid.model_copy(update={"high": last.bid.high + Decimal("0.00005")}),
            "ask": last.ask.model_copy(update={"high": last.ask.high + Decimal("0.00005")}),
        }
    )
    decision = BaselineScalper(configuration()).evaluate(
        ctx.model_copy(update={"candles": (*ctx.candles[:-1], enlarged)})
    )
    assert decision.outcome == "CANDIDATE"


def test_future_and_delayed_candles_never_enter_indicators() -> None:
    ctx = context()
    last = ctx.candles[-1]
    for changed in [
        last.model_copy(update={"available_at": ctx.decision_at + timedelta(seconds=1)}),
        last.model_copy(update={"closed_at": ctx.decision_at + timedelta(seconds=1)}),
        last.model_copy(update={"completed": False}),
    ]:
        decision = BaselineScalper(configuration()).evaluate(
            ctx.model_copy(update={"candles": (*ctx.candles[:-1], changed)})
        )
        assert decision.reason_codes == ("INPUT_NOT_AVAILABLE",) and decision.signal is None


def test_gaps_duplicates_and_stale_input_block() -> None:
    ctx = context()
    decision = BaselineScalper(configuration()).evaluate(
        ctx.model_copy(
            update={
                "candles": ctx.candles[:15] + ctx.candles[16:],
                "sequences": ctx.sequences[:15] + ctx.sequences[16:],
            }
        )
    )
    assert decision.reason_codes == ("NONCONTIGUOUS_WARMUP",)
    duplicate = ctx.model_copy(
        update={
            "candles": (*ctx.candles[:-1], ctx.candles[-2]),
            "sequences": (*ctx.sequences[:-1], ctx.sequences[-2]),
        }
    )
    assert BaselineScalper(configuration()).evaluate(duplicate).reason_codes == (
        "INPUT_ORDER_INVALID",
    )
    stale = ctx.model_copy(update={"decision_at": ctx.decision_at + timedelta(minutes=2)})
    assert BaselineScalper(configuration()).evaluate(stale).reason_codes == ("DATA_STALE",)


def test_spread_volatility_symbol_basis_and_sessions_block() -> None:
    ctx = context()
    strategy = BaselineScalper(configuration())
    last = ctx.candles[-1]
    wide = OHLC.model_validate(
        {
            field: getattr(last.bid, field) + Decimal("0.001")
            for field in ("open", "high", "low", "close")
        }
    )
    assert strategy.evaluate(
        ctx.model_copy(
            update={"candles": (*ctx.candles[:-1], last.model_copy(update={"ask": wide}))}
        )
    ).reason_codes == ("SPREAD_FILTER_FAILED",)
    assert BaselineScalper(configuration(min_atr_fraction="0.001")).evaluate(ctx).reason_codes == (
        "VOLATILITY_FILTER_FAILED",
    )
    assert BaselineScalper(configuration(allowed_symbols=["NOT_THE_SOURCE_SYMBOL"])).evaluate(
        ctx
    ).reason_codes == ("INSTRUMENT_OR_TIMEFRAME_INELIGIBLE",)
    assert strategy.evaluate(
        ctx.model_copy(update={"manifest": ctx.manifest.model_copy(update={"price_basis": "MID"})})
    ).reason_codes == ("PAIRED_CANDLES_REQUIRED",)
    assert strategy.evaluate(
        ctx.model_copy(update={"manifest": ctx.manifest.model_copy(update={"sessions": ()})})
    ).reason_codes == ("SESSION_CLOSED",)


def test_configuration_hash_and_signal_authority_are_fixed() -> None:
    assert configuration_hash(configuration()) == configuration_hash(configuration())
    assert configuration_hash(configuration()) != configuration_hash(configuration(fast_period=8))
    decision = BaselineScalper(configuration()).evaluate(context())
    with pytest.raises(ValidationError):
        ResearchSignal.model_validate(decision.signal.model_dump() | {"execution_eligible": True})
