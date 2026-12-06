"""Pure baseline technical rules. No database, ML, risk, news or broker calls."""

import hashlib
from datetime import timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from services.market_data.schemas import TIMEFRAMES
from services.market_data.validation import session_open
from services.trading_engine.schemas import (
    BaselineConfig,
    ResearchContext,
    ResearchSignal,
    StrategyDecision,
)

STORAGE_INCREMENT = Decimal("0.0000000001")


def configuration_hash(config: BaselineConfig) -> str:
    return hashlib.sha256(config.model_dump_json().encode()).hexdigest()


def average(values: list[Decimal]) -> Decimal:
    return sum(values, Decimal(0)) / Decimal(len(values))


class BaselineScalper:
    def __init__(self, config: BaselineConfig) -> None:
        self.config = config

    def evaluate(self, context: ResearchContext) -> StrategyDecision:
        config = self.config

        def reject(
            code: str,
            message: str,
            indicators: dict[str, str] | None = None,
            outcome: str = "INELIGIBLE",
        ) -> StrategyDecision:
            return StrategyDecision.model_validate(
                {
                    "outcome": outcome,
                    "reason_codes": [code],
                    "explanation": message,
                    "indicators": indicators or {},
                }
            )

        meta = context.manifest
        if (
            meta.symbol not in config.allowed_symbols
            or meta.timeframe not in config.allowed_timeframes
        ):
            return reject(
                "INSTRUMENT_OR_TIMEFRAME_INELIGIBLE",
                "Source symbol/timeframe is not explicitly configured.",
            )
        if meta.kind != "CANDLES" or meta.price_basis != "BID_ASK":
            return reject(
                "PAIRED_CANDLES_REQUIRED",
                "Candidate research requires both bid and ask candles; no spread is invented.",
            )
        if not session_open(context.decision_at, meta):
            return reject(
                "SESSION_CLOSED",
                "A new candidate cannot start outside declared source trading sessions.",
            )
        if len(context.candles) < config.warmup_bars:
            return reject(
                "WARMUP_INCOMPLETE",
                f"At least {config.warmup_bars} available completed candles are required.",
            )
        seconds = TIMEFRAMES[meta.timeframe]
        # Check all supplied input before selecting a trailing window.
        for index, candle in enumerate(context.candles):
            if (
                not candle.completed
                or candle.closed_at > context.decision_at
                or candle.available_at > context.decision_at
            ):
                return reject(
                    "INPUT_NOT_AVAILABLE",
                    "Every input candle must be complete and known at decision time.",
                )
            if candle.bid is None or candle.ask is None or candle.mid is not None:
                return reject(
                    "PAIRED_CANDLES_REQUIRED",
                    "Both sides must remain separate for every input candle.",
                )
            if candle.closed_at - candle.opened_at != timedelta(seconds=seconds):
                return reject(
                    "TIMEFRAME_MISMATCH",
                    "Input candle duration differs from the declared timeframe.",
                )
            if index and (
                candle.opened_at <= context.candles[index - 1].opened_at
                or context.sequences[index] <= context.sequences[index - 1]
            ):
                return reject(
                    "INPUT_ORDER_INVALID",
                    "Input candles and source sequences must be strictly ordered.",
                )
        candles = context.candles[-config.warmup_bars :]
        for previous, current in zip(candles, candles[1:]):
            if current.opened_at != previous.closed_at:
                return reject(
                    "NONCONTIGUOUS_WARMUP",
                    "Session breaks, missing data and delayed candles require a new contiguous warm-up.",
                )
        last = candles[-1]
        if context.decision_at - last.closed_at > timedelta(
            seconds=seconds * config.max_data_age_bars
        ):
            return reject(
                "DATA_STALE",
                "Latest completed candle exceeds the configured research freshness bound.",
            )
        bid = [c.bid for c in candles]
        assert all(b is not None for b in bid)
        # Checked above; local concrete values keep strategy arithmetic Decimal-only.
        bars = [b for b in bid if b is not None]
        closes = [b.close for b in bars]
        fast = average(closes[-config.fast_period :])
        slow = average(closes[-config.slow_period :])
        previous_slow = average(closes[-config.slow_period - 1 : -1])
        ranges = [
            max(
                current.high - current.low,
                abs(current.high - previous.close),
                abs(current.low - previous.close),
            )
            for previous, current in zip(bars, bars[1:])
        ]
        atr = average(ranges[-config.atr_period :])
        current_bar = bars[-1]
        assert last.ask is not None and last.bid is not None
        spread = last.ask.close - last.bid.close
        indicators = {
            key: str(value)
            for key, value in {
                "sma_fast": fast,
                "sma_slow": slow,
                "previous_sma_slow": previous_slow,
                "atr": atr,
                "spread": spread,
            }.items()
        }
        if (
            atr <= 0
            or not config.min_atr_fraction <= atr / current_bar.close <= config.max_atr_fraction
        ):
            return reject(
                "VOLATILITY_FILTER_FAILED",
                "ATR must lie within configured relative-price bounds.",
                indicators,
            )
        if spread / atr > config.max_spread_to_atr:
            return reject(
                "SPREAD_FILTER_FAILED",
                "Closing bid/ask spread exceeds the configured ATR fraction.",
                indicators,
            )
        breakout = bars[-config.breakout_period - 1 : -1]
        if (
            fast > slow
            and slow > previous_slow
            and current_bar.close > max(b.high for b in breakout)
        ):
            direction = "BUY"
            entry = last.ask.close
            stop = (entry - config.stop_atr_multiple * atr).quantize(
                STORAGE_INCREMENT, rounding=ROUND_FLOOR
            )
            target = (entry + config.target_atr_multiple * atr).quantize(
                STORAGE_INCREMENT, rounding=ROUND_CEILING
            )
            trend = "UPTREND"
            confirmation = "BREAKOUT_ABOVE_PRIOR_HIGHS"
        elif (
            fast < slow
            and slow < previous_slow
            and current_bar.close < min(b.low for b in breakout)
        ):
            direction = "SELL"
            entry = last.bid.close
            stop = (entry + config.stop_atr_multiple * atr).quantize(
                STORAGE_INCREMENT, rounding=ROUND_CEILING
            )
            target = (entry - config.target_atr_multiple * atr).quantize(
                STORAGE_INCREMENT, rounding=ROUND_FLOOR
            )
            trend = "DOWNTREND"
            confirmation = "BREAKOUT_BELOW_PRIOR_LOWS"
        else:
            return reject(
                "ENTRY_RULES_NOT_MET",
                "Trend direction, trend slope and strict completed-candle breakout did not all agree.",
                indicators,
                "NO_SETUP",
            )
        if min(entry, stop, target) <= 0:
            return reject(
                "PROTECTIVE_PRICES_INVALID",
                "Calculated protective prices must be positive.",
                indicators,
            )
        reasons = (
            "COMPLETED_INPUTS_AVAILABLE",
            "CONTIGUOUS_WARMUP_PASSED",
            trend,
            confirmation,
            "VOLATILITY_FILTER_PASSED",
            "SPREAD_FILTER_PASSED",
            "RESEARCH_ONLY",
        )
        signal = ResearchSignal.model_validate(
            {
                "configuration_sha256": configuration_hash(config),
                "symbol": meta.symbol,
                "timeframe": meta.timeframe,
                "direction": direction,
                "decision_at": context.decision_at,
                "input_available_at": max(c.available_at for c in candles),
                "proposed_entry": entry,
                "stop_loss": stop,
                "take_profit": target,
                "expires_at": context.decision_at + timedelta(seconds=seconds),
                "maximum_exit_at": context.decision_at
                + timedelta(seconds=seconds * config.maximum_holding_bars),
                "input_sequences": context.sequences[-config.warmup_bars :],
                "reason_codes": reasons,
                "explanation": f"Unexecuted {direction} research candidate: trend and prior-candle breakout agree. Entry is a historical closing quote reference, not a fill. Proposed exits use ATR; broker tick/stop validation, news clearance, ML evidence and independent risk approval remain required.",
            }
        )
        return StrategyDecision(
            outcome="CANDIDATE",
            reason_codes=reasons,
            explanation=signal.explanation,
            indicators=indicators,
            signal=signal,
        )
