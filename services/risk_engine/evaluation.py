"""Central pure pre-trade evaluation. Uses trusted adapter evidence, never strategy confidence."""

import hashlib
from datetime import UTC, datetime, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, localcontext

from services.market_data.schemas import FIAT_CURRENCIES
from services.risk_engine.schemas import (
    AccountEvidence,
    ContractEvidence,
    LossState,
    MarketEvidence,
    NewsEvidence,
    PositionBook,
    ProposedOrder,
    RiskConfig,
    RiskResult,
    StrategyEvidence,
)

ZERO = Decimal(0)
UNIT = Decimal("0.0000000001")


def request_hash(order: ProposedOrder, config: RiskConfig) -> str:
    return hashlib.sha256(
        (order.model_dump_json() + "\n" + config.model_dump_json()).encode()
    ).hexdigest()


def evaluate_trade(
    order: ProposedOrder,
    account: AccountEvidence | None,
    positions: PositionBook | None,
    market: MarketEvidence | None,
    news: NewsEvidence | None,
    config: RiskConfig,
    *,
    contract: ContractEvidence | None,
    strategy: StrategyEvidence | None,
    losses: LossState | None,
    now: datetime,
    runtime_mode: str = "LIVE_LOCKED",
    killed: bool = True,
    control_generation: int = 0,
    reserved_loss: Decimal = ZERO,
    reserved_margin: Decimal = ZERO,
    reserved_count: int = 0,
    duplicate: bool = False,
) -> RiskResult:
    if now.utcoffset() is None:
        raise ValueError("Risk clock must be aware")
    now = now.astimezone(UTC)
    with localcontext() as ctx:
        ctx.prec = 50
        return _evaluate(
            order,
            account,
            positions,
            market,
            news,
            config,
            contract=contract,
            strategy=strategy,
            losses=losses,
            now=now,
            runtime_mode=runtime_mode,
            killed=killed,
            control_generation=control_generation,
            reserved_loss=reserved_loss,
            reserved_margin=reserved_margin,
            reserved_count=reserved_count,
            duplicate=duplicate,
        )


def _evaluate(
    order: ProposedOrder,
    account: AccountEvidence | None,
    positions: PositionBook | None,
    market: MarketEvidence | None,
    news: NewsEvidence | None,
    config: RiskConfig,
    *,
    contract: ContractEvidence | None,
    strategy: StrategyEvidence | None,
    losses: LossState | None,
    now: datetime,
    runtime_mode: str,
    killed: bool,
    control_generation: int,
    reserved_loss: Decimal,
    reserved_margin: Decimal,
    reserved_count: int,
    duplicate: bool,
) -> RiskResult:
    reasons: list[str] = []

    def block(code: str) -> None:
        if code not in reasons:
            reasons.append(code)

    def fresh(at: datetime, maximum: int) -> bool:
        return ZERO <= Decimal(str((now - at).total_seconds())) <= maximum

    expires = min(
        order.expires_at,
        order.created_at + timedelta(seconds=config.signal_max_age_seconds),
        now + timedelta(seconds=config.decision_ttl_seconds),
    )
    expires = min(
        expires, now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    )
    for expiring_evidence, age in (
        (account, config.account_max_age_seconds),
        (positions, config.account_max_age_seconds),
        (market, config.quote_max_age_seconds),
        (contract, config.spec_max_age_seconds),
    ):
        if expiring_evidence is not None:
            expires = min(expires, expiring_evidence.observed_at + timedelta(seconds=age))
    if contract is not None and contract.conversion_observed_at is not None:
        expires = min(
            expires,
            contract.conversion_observed_at + timedelta(seconds=config.account_max_age_seconds),
        )
    if news is not None:
        expires = min(
            expires,
            news.coverage_end,
            news.retrieved_at + timedelta(seconds=config.news_max_age_seconds),
        )
    if news is not None and news.expires_at is not None:
        expires = min(expires, news.expires_at)
    evidence = [account, positions, market, news, contract, strategy, losses]
    fingerprint = hashlib.sha256(
        (
            request_hash(order, config)
            + "|"
            + "|".join(
                item.model_dump_json() if item is not None else "missing" for item in evidence
            )
            + f"|{runtime_mode}|{killed}|{control_generation}|{reserved_loss}|{reserved_margin}|{reserved_count}|{now.isoformat()}"
        ).encode()
    ).hexdigest()

    def result(**values: object) -> RiskResult:
        return RiskResult.model_validate(
            {
                "approved": not reasons,
                "reason_codes": reasons or ["RISK_CHECKS_PASSED"],
                "explanation": "New entry rejected: " + ", ".join(reasons)
                if reasons
                else "Intended risk dimensions approved for the bound request; execution integration remains unavailable.",
                "request_sha256": fingerprint,
                "expires_at": expires,
                "control_generation": control_generation,
                **values,
            }
        )

    if killed:
        block("EMERGENCY_STOP_ACTIVE")
    if runtime_mode not in {"BACKTEST", "PAPER_SIMULATION", "DEMO"} or order.mode != runtime_mode:
        block("MODE_LOCKED_OR_MISMATCH")
    if order.created_at > now or order.expires_at <= now or order.expires_at <= order.created_at:
        block("ORDER_EXPIRED_OR_FUTURE")
    if (now - order.created_at).total_seconds() > config.signal_max_age_seconds:
        block("ORDER_STALE")
    if duplicate:
        block("DUPLICATE_ORDER")
    if (
        not reserved_loss.is_finite()
        or reserved_loss < 0
        or not reserved_margin.is_finite()
        or reserved_margin < 0
        or reserved_count < 0
    ):
        block("RESERVATION_STATE_INVALID")
    if account is None:
        block("ACCOUNT_UNAVAILABLE")
    elif (
        account.account_ref != order.account_ref
        or account.mode != order.mode
        or not fresh(account.observed_at, config.account_max_age_seconds)
    ):
        block("ACCOUNT_IDENTITY_OR_FRESHNESS_INVALID")
    if account and (
        not account.cashflows_verified
        or not account.fees_and_floating_in_equity
        or not account.trading_permitted
    ):
        block("ACCOUNT_STATE_UNVERIFIED")
    if positions is None:
        block("POSITIONS_UNAVAILABLE")
    elif (
        account is None
        or positions.account_ref != order.account_ref
        or positions.currency != account.currency
        or not positions.reconciled
        or not fresh(positions.observed_at, config.account_max_age_seconds)
    ):
        block("POSITION_STATE_UNVERIFIED")
    elif len({p.position_id for p in positions.positions}) != len(positions.positions) or any(
        not p.stop_protected for p in positions.positions
    ):
        block("POSITION_PROTECTION_INVALID")
    if market is None:
        block("QUOTE_UNAVAILABLE")
    elif (
        market.symbol != order.symbol
        or not fresh(market.observed_at, config.quote_max_age_seconds)
        or market.available_at > now
    ):
        block("QUOTE_STALE_OR_UNAVAILABLE")
    elif not market.session_open or market.abnormal_volatility:
        block("MARKET_RESTRICTED")
    if market and order.mode == "DEMO" and market.source_kind != "BROKER":
        block("BROKER_QUOTE_REQUIRED")
    if contract is None:
        block("CONTRACT_UNAVAILABLE")
    elif (
        contract.symbol != order.symbol
        or contract.account_ref != order.account_ref
        or not contract.broker_reported
        or not contract.linear_loss_and_margin_verified
        or not contract.costs_verified
        or not fresh(contract.observed_at, config.spec_max_age_seconds)
    ):
        block("CONTRACT_UNVERIFIED")
    if (
        strategy is None
        or not strategy.independently_validated
        or not strategy.model_approved
        or strategy.model_version_id is None
    ):
        block("STRATEGY_OR_MODEL_UNVALIDATED")
    if news is None:
        block("NEWS_UNAVAILABLE")
    elif (
        contract is None
        or not {contract.base_currency, contract.quote_currency} <= set(news.currencies)
        or not news.validated
        or not news.passed_releases_verified
        or news.restricted
        or not news.coverage_start <= now < news.coverage_end
        or not fresh(news.retrieved_at, config.news_max_age_seconds)
    ):
        block("NEWS_RESTRICTED_OR_UNVERIFIED")
    if news is not None and (
        (news.expires_at is not None and news.expires_at <= now)
        or (news.assessed_at is not None and news.assessed_at > now)
    ):
        block("NEWS_ASSESSMENT_EXPIRED_OR_FUTURE")
    daily_loss = None
    drawdown = None
    if losses is None or account is None or losses.day != now.date():
        block("LOSS_BASELINE_UNAVAILABLE")
    else:
        daily_loss = max(
            ZERO,
            losses.opening_equity
            + account.cumulative_cashflow
            - losses.opening_cashflow
            - account.equity,
        )
        adjusted = account.equity - account.cumulative_cashflow
        drawdown = max(ZERO, (losses.peak_adjusted_equity - adjusted) / losses.peak_adjusted_equity)
        if losses.daily_latched or daily_loss >= losses.opening_equity * config.daily_loss_fraction:
            block("DAILY_LOSS_LIMIT")
        if losses.drawdown_latched or drawdown >= config.max_drawdown_fraction:
            block("DRAWDOWN_LIMIT")
    if contract is not None and (
        contract.base_currency not in FIAT_CURRENCIES
        or contract.quote_currency not in FIAT_CURRENCIES
        or contract.base_currency == contract.quote_currency
    ):
        block("UNSUPPORTED_FOREX_CONTRACT")
    if expires <= now:
        block("EVIDENCE_EXPIRING")
    if order.stop_loss is None:
        block("STOP_LOSS_REQUIRED")
    if order.take_profit is None:
        block("TAKE_PROFIT_REQUIRED")
    if reasons:
        return result(daily_loss=daily_loss, drawdown_fraction=drawdown)
    assert account and positions and market and contract and order.stop_loss and order.take_profit
    tick = contract.tick_size
    if any(price % tick != 0 for price in (order.entry_price, order.stop_loss, order.take_profit)):
        block("BROKER_PRICE_GRID_INVALID")
    spread = market.ask - market.bid
    if spread > tick * config.max_spread_ticks:
        block("SPREAD_LIMIT")
    executable = market.ask if order.direction == "BUY" else market.bid
    if abs(order.entry_price - executable) > tick * config.max_slippage_ticks:
        block("SLIPPAGE_LIMIT")
    minimum = tick * contract.minimum_stop_ticks
    if order.direction == "BUY":
        if (
            not order.stop_loss < market.bid
            or market.bid - order.stop_loss < minimum
            or order.take_profit <= market.ask
            or order.take_profit - market.ask < minimum
        ):
            block("INVALID_PROTECTIVE_PRICES")
        adverse_entry = max(order.entry_price, market.ask) + tick * config.max_slippage_ticks
    else:
        if (
            not order.stop_loss > market.ask
            or order.stop_loss - market.ask < minimum
            or order.take_profit >= market.bid
            or market.bid - order.take_profit < minimum
        ):
            block("INVALID_PROTECTIVE_PRICES")
        adverse_entry = min(order.entry_price, market.bid) - tick * config.max_slippage_ticks
    rate = Decimal(1)
    if contract.tick_value_currency != account.currency:
        if (
            contract.conversion_rate is None
            or not contract.conversion_verified
            or contract.conversion_observed_at is None
            or not fresh(contract.conversion_observed_at, config.account_max_age_seconds)
        ):
            block("CURRENCY_CONVERSION_UNAVAILABLE")
        else:
            rate = contract.conversion_rate
    elif contract.conversion_rate not in (None, Decimal(1)):
        block("CURRENCY_CONVERSION_INVALID")
    if adverse_entry <= 0:
        block("ADVERSE_ENTRY_INVALID")
    open_risk = sum((p.intended_loss_account_currency for p in positions.positions), ZERO)
    if len(positions.positions) + reserved_count >= config.max_positions:
        block("CONCURRENT_EXPOSURE_LIMIT")
    if reasons:
        return result(daily_loss=daily_loss, drawdown_fraction=drawdown)
    loss_per_lot = (
        abs(adverse_entry - order.stop_loss) / tick * contract.tick_value_loss * rate
        + contract.commission_round_trip_per_lot
    )
    budget = (account.equity * config.max_risk_fraction).quantize(UNIT, rounding=ROUND_FLOOR)
    budget = min(
        budget,
        max(ZERO, account.equity * config.max_aggregate_risk_fraction - open_risk - reserved_loss),
    )
    assert losses is not None and daily_loss is not None and drawdown is not None
    daily_capacity = (
        losses.opening_equity * config.daily_loss_fraction - daily_loss - open_risk - reserved_loss
    )
    drawdown_capacity = (
        losses.peak_adjusted_equity * (config.max_drawdown_fraction - drawdown)
        - open_risk
        - reserved_loss
    )
    budget = max(ZERO, min(budget, daily_capacity, drawdown_capacity))
    remaining_margin = max(ZERO, account.free_margin - reserved_margin)
    if budget <= contract.fixed_fee or remaining_margin <= 0:
        block("RISK_OR_MARGIN_CAPACITY_EXHAUSTED")
        return result(risk_budget=budget, daily_loss=daily_loss, drawdown_fraction=drawdown)
    maximum = min(
        (budget - contract.fixed_fee) / loss_per_lot,
        remaining_margin / contract.margin_upper_bound_per_lot,
        contract.volume_max,
    )
    volume = (maximum / contract.volume_step).to_integral_value(
        rounding=ROUND_FLOOR
    ) * contract.volume_step
    loss = (volume * loss_per_lot + contract.fixed_fee).quantize(UNIT, rounding=ROUND_CEILING)
    margin = (volume * contract.margin_upper_bound_per_lot).quantize(UNIT, rounding=ROUND_CEILING)
    if volume < contract.volume_min or volume <= 0:
        block("VOLUME_BELOW_BROKER_MINIMUM")
    if loss > budget or margin > remaining_margin:
        block("RISK_OR_MARGIN_CEILING_EXCEEDED")
    if reasons:
        return result(risk_budget=budget, daily_loss=daily_loss, drawdown_fraction=drawdown)
    return result(
        volume=volume,
        intended_loss=loss,
        margin_required=margin,
        risk_budget=budget,
        daily_loss=daily_loss,
        drawdown_fraction=drawdown,
    )
