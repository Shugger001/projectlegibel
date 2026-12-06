"""Short, serialized pre-trade transactions. No network calls or dispatch inside locks."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from time import monotonic

from sqlalchemy import func, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from apps.api.models import (
    AccountSnapshot,
    AuditRecord,
    ModelVersion,
    RiskAccountState,
    RiskAssessment,
    RiskReservation,
    SafetyControl,
    Signal,
    StrategyVersion,
    SystemEvent,
)
from packages.shared_schemas.database import SCHEMA_REVISION
from services.news.evaluation import NewsAssessment
from services.risk_engine.evaluation import evaluate_trade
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


class RiskStateUnavailable(RuntimeError):
    pass


def safety_locked(session: Session) -> SafetyControl:
    if (
        session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        != SCHEMA_REVISION
    ):
        raise RiskStateUnavailable("Risk schema unavailable")
    control = session.scalar(select(SafetyControl).where(SafetyControl.id == 1).with_for_update())
    if control is None:
        raise RiskStateUnavailable("Safety state missing")
    return control


def engage_stop(engine: Engine, *, reason: str, now: datetime) -> int:
    if not reason.strip() or len(reason) > 500 or now.utcoffset() is None:
        raise ValueError("Use an aware timestamp and a nonempty bounded reason")
    try:
        with Session(engine) as session, session.begin():
            control = safety_locked(session)
            if not control.engaged:
                control.engaged = True
                control.generation += 1
                control.reason = reason
                control.updated_at = now
                session.add(
                    AuditRecord(
                        actor="local-risk-control",
                        action="EMERGENCY_STOP_ENGAGED",
                        target="safety:1",
                        explanation=reason,
                    )
                )
                session.add(
                    SystemEvent(
                        code="EMERGENCY_STOP_ENGAGED",
                        message="New entry risk approvals blocked. Existing positions are not automatically closed.",
                    )
                )
            generation = control.generation
        return generation
    except Exception as exc:
        raise RiskStateUnavailable(
            "Stop could not be persisted; database failure blocks all risk approval"
        ) from exc


def update_losses(
    session: Session, account: AccountEvidence, config: RiskConfig, now: datetime
) -> tuple[LossState | None, list[str], RiskAccountState | None]:
    problems: list[str] = []
    row = session.scalar(
        select(RiskAccountState)
        .where(RiskAccountState.account_ref == account.account_ref)
        .with_for_update()
    )
    snapshot = session.get(AccountSnapshot, account.snapshot_id)
    matches = (
        snapshot is not None
        and snapshot.account_ref == account.account_ref
        and snapshot.mode == account.mode
        and snapshot.currency == account.currency
        and snapshot.equity == account.equity
        and snapshot.free_margin == account.free_margin
        and snapshot.observed_at == account.observed_at
    )
    if not matches:
        return None, ["ACCOUNT_SNAPSHOT_MISMATCH"], row
    if (
        account.observed_at > now
        or (now - account.observed_at).total_seconds() > config.account_max_age_seconds
        or not account.cashflows_verified
        or not account.fees_and_floating_in_equity
    ):
        return None, ["ACCOUNT_EVIDENCE_INVALID"], row
    if row and (
        row.currency != account.currency
        or row.mode != account.mode
        or row.tracking_epoch != account.tracking_epoch
        or account.observed_at < row.last_observed_at
        or account.snapshot_id < row.last_snapshot_id
    ):
        return None, ["ACCOUNT_HISTORY_DISCREPANCY"], row
    needs_open = row is None or row.day_utc != now.date()
    if needs_open and (
        not account.opening_verified
        or account.opening_day != now.date()
        or account.opening_equity is None
        or account.opening_cashflow is None
    ):
        return None, ["DAY_OPENING_EVIDENCE_REQUIRED"], row
    if row is None:
        if (
            not account.historical_peak_verified
            or account.historical_peak_adjusted_equity is None
            or account.tracking_epoch > account.observed_at
        ):
            return None, ["HISTORICAL_PEAK_REQUIRED"], None
        row = RiskAccountState(
            account_ref=account.account_ref,
            currency=account.currency,
            mode=account.mode,
            tracking_epoch=account.tracking_epoch,
            day_utc=now.date(),
            opening_equity=account.opening_equity,
            opening_cashflow=account.opening_cashflow,
            peak_adjusted_equity=max(
                account.historical_peak_adjusted_equity,
                account.equity - account.cumulative_cashflow,
            ),
            daily_latched=False,
            drawdown_latched=False,
            last_observed_at=account.observed_at,
            last_snapshot_id=account.snapshot_id,
        )
        session.add(row)
        session.flush()
    elif needs_open:
        assert account.opening_equity is not None and account.opening_cashflow is not None
        row.day_utc = now.date()
        row.opening_equity = account.opening_equity
        row.opening_cashflow = account.opening_cashflow
        row.daily_latched = False
    elif account.opening_verified and (
        account.opening_day != row.day_utc
        or account.opening_equity != row.opening_equity
        or account.opening_cashflow != row.opening_cashflow
    ):
        return None, ["DAY_BASELINE_CHANGE_REFUSED"], row
    adjusted = account.equity - account.cumulative_cashflow
    row.peak_adjusted_equity = max(row.peak_adjusted_equity, adjusted)
    daily = max(
        Decimal(0),
        row.opening_equity + account.cumulative_cashflow - row.opening_cashflow - account.equity,
    )
    drawdown = max(Decimal(0), (row.peak_adjusted_equity - adjusted) / row.peak_adjusted_equity)
    was_daily, was_drawdown = row.daily_latched, row.drawdown_latched
    row.daily_latched = (
        row.daily_latched or daily >= row.opening_equity * config.daily_loss_fraction
    )
    row.drawdown_latched = row.drawdown_latched or drawdown >= config.max_drawdown_fraction
    if (row.daily_latched and not was_daily) or (row.drawdown_latched and not was_drawdown):
        session.add(
            SystemEvent(
                code="RISK_LOSS_LIMIT_LATCHED",
                message="Daily-loss or independent drawdown limit reached. New entries blocked until valid reset or authorized recovery.",
            )
        )
        session.add(
            AuditRecord(
                actor="risk-engine",
                action="LOSS_LIMIT_LATCHED",
                target=f"risk-account:{row.id}",
                explanation="Persisted breach latch; application restart and equity recovery cannot clear it.",
            )
        )
    row.last_observed_at = account.observed_at
    row.last_snapshot_id = account.snapshot_id
    return (
        LossState(
            day=row.day_utc,
            opening_equity=row.opening_equity,
            opening_cashflow=row.opening_cashflow,
            peak_adjusted_equity=row.peak_adjusted_equity,
            daily_latched=row.daily_latched,
            drawdown_latched=row.drawdown_latched,
        ),
        problems,
        row,
    )


class PersistentRiskManager:
    def __init__(
        self, engine: Engine, config: RiskConfig, *, runtime_mode: str = "LIVE_LOCKED"
    ) -> None:
        self.engine, self.config, self.runtime_mode = engine, config, runtime_mode

    def assess(
        self,
        order: ProposedOrder,
        account: AccountEvidence | None,
        positions: PositionBook | None,
        market: MarketEvidence | None,
        news: NewsEvidence | None,
        contract: ContractEvidence | None,
        strategy: StrategyEvidence | None,
        *,
        now: datetime,
        calendar_guard: Callable[[Session, datetime], bool] | None = None,
        calendar_assessment: NewsAssessment | None = None,
    ) -> RiskResult:
        if now.utcoffset() is None:
            raise ValueError("Risk clock must be aware")
        now = now.astimezone(UTC)
        started = monotonic()
        try:
            with Session(self.engine) as session, session.begin():
                # All callers take global safety before the account row. No broker/model/network work occurs here.
                control = safety_locked(session)
                current_now = now + timedelta(seconds=monotonic() - started)
                signal = session.get(Signal, order.signal_id)
                extra = []
                if signal is None:
                    raise RiskStateUnavailable("Signal evidence missing")
                if (
                    signal.symbol != order.symbol
                    or signal.direction != order.direction
                    or signal.entry_price != order.entry_price
                    or signal.stop_loss != order.stop_loss
                    or signal.take_profit != order.take_profit
                    or signal.origin_mode != order.mode
                ):
                    extra.append("SIGNAL_BINDING_MISMATCH")
                if (
                    signal.decision_at > current_now
                    or (current_now - signal.decision_at).total_seconds()
                    > self.config.signal_max_age_seconds
                    or signal.input_available_at is None
                    or signal.input_available_at > current_now
                ):
                    extra.append("SIGNAL_UNAVAILABLE_OR_STALE")
                registered = session.get(StrategyVersion, signal.strategy_version_id)
                model = (
                    session.get(ModelVersion, signal.model_version_id)
                    if signal.model_version_id
                    else None
                )
                if (
                    strategy is None
                    or strategy.strategy_version_id != signal.strategy_version_id
                    or strategy.model_version_id != signal.model_version_id
                    or registered is None
                    or registered.validation_status != "APPROVED"
                    or model is None
                    or model.validation_status != "APPROVED"
                    or model.strategy_version_id != signal.strategy_version_id
                ):
                    extra.append("PERSISTED_STRATEGY_OR_MODEL_UNAPPROVED")
                prior = session.scalar(
                    select(RiskAssessment.id).where(
                        RiskAssessment.command_id == str(order.command_id)
                    )
                )
                losses = None
                state = None
                if account is not None:
                    losses, issues, state = update_losses(
                        session, account, self.config, current_now
                    )
                    extra.extend(issues)
                reserved_loss = Decimal(0)
                reserved_margin = Decimal(0)
                reserved_count = 0
                duplicate = prior is not None
                if state is not None:
                    reserved_loss, reserved_margin, reserved_count = session.execute(
                        select(
                            func.coalesce(func.sum(RiskReservation.intended_loss), 0),
                            func.coalesce(func.sum(RiskReservation.margin_required), 0),
                            func.count(),
                        ).where(RiskReservation.account_state_id == state.id)
                    ).one()
                    duplicate = (
                        duplicate
                        or session.scalar(
                            select(RiskReservation.id).where(
                                RiskReservation.account_state_id == state.id,
                                RiskReservation.signal_id == order.signal_id,
                            )
                        )
                        is not None
                    )
                if calendar_assessment is not None and calendar_assessment.restricted:
                    extra.extend(calendar_assessment.reason_codes)
                if calendar_guard is not None:
                    try:
                        if not calendar_guard(
                            session, now + timedelta(seconds=monotonic() - started)
                        ):
                            extra.append("CALENDAR_SNAPSHOT_SUPERSEDED_OR_UNAVAILABLE")
                    except Exception:
                        extra.append("CALENDAR_RECHECK_FAILED")
                result = evaluate_trade(
                    order,
                    account,
                    positions,
                    market,
                    news,
                    self.config,
                    contract=contract,
                    strategy=strategy,
                    losses=losses,
                    now=now + timedelta(seconds=monotonic() - started),
                    runtime_mode=self.runtime_mode,
                    killed=control.engaged,
                    control_generation=control.generation,
                    reserved_loss=reserved_loss,
                    reserved_margin=reserved_margin,
                    reserved_count=reserved_count,
                    duplicate=duplicate,
                )
                if extra:
                    reasons = tuple(dict.fromkeys((*result.reason_codes, *extra)))
                    result = result.model_copy(
                        update={
                            "approved": False,
                            "reason_codes": tuple(r for r in reasons if r != "RISK_CHECKS_PASSED"),
                            "explanation": "Persistent evidence rejected: " + ", ".join(extra),
                            "volume": None,
                            "intended_loss": None,
                            "margin_required": None,
                        }
                    )
                if prior is not None:
                    return result
                snapshot_id = (
                    account.snapshot_id
                    if account is not None
                    and session.get(AccountSnapshot, account.snapshot_id) is not None
                    else None
                )
                assessment = RiskAssessment(
                    signal_id=order.signal_id,
                    account_snapshot_id=snapshot_id,
                    configuration_version=self.config.version,
                    approved=result.approved,
                    reason_codes=list(result.reason_codes),
                    explanation=result.explanation,
                    intended_loss=result.intended_loss,
                    approved_volume=result.volume,
                    expires_at=result.expires_at,
                    command_id=str(order.command_id),
                    request_sha256=result.request_sha256,
                    decision_payload={
                        **result.model_dump(mode="json"),
                        "configuration": self.config.model_dump(mode="json"),
                        "calendar_assessment": calendar_assessment.model_dump(mode="json")
                        if calendar_assessment is not None
                        else None,
                        "evidence": {
                            name: value.model_dump(mode="json") if value is not None else None
                            for name, value in {
                                "order": order,
                                "account": account,
                                "positions": positions,
                                "market": market,
                                "news": news,
                                "contract": contract,
                                "strategy": strategy,
                            }.items()
                        },
                    },
                )
                session.add(assessment)
                session.flush()
                if result.approved:
                    assert (
                        state is not None
                        and result.intended_loss is not None
                        and result.margin_required is not None
                    )
                    session.add(
                        RiskReservation(
                            assessment_id=assessment.id,
                            account_state_id=state.id,
                            signal_id=order.signal_id,
                            intended_loss=result.intended_loss,
                            margin_required=result.margin_required,
                            control_generation=control.generation,
                        )
                    )
                session.add(
                    AuditRecord(
                        actor="risk-engine",
                        action="PRE_TRADE_RISK_DECISION",
                        target=f"risk-assessment:{assessment.id}",
                        explanation="Risk dimensions recorded; execution eligibility remains false. "
                        + ", ".join(result.reason_codes),
                    )
                )
                session.add(
                    SystemEvent(
                        code="RISK_APPROVED" if result.approved else "RISK_REJECTED",
                        message="Pre-trade assessment recorded: " + ", ".join(result.reason_codes),
                    )
                )
                session.flush()
                if result.approved and result.expires_at <= now + timedelta(
                    seconds=monotonic() - started
                ):
                    raise RiskStateUnavailable("Approval evidence expired before commit")
            return result
        except Exception as exc:
            raise RiskStateUnavailable("Risk persistence failed; no approval may be used") from exc
