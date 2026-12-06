"""Supported persistent risk entry point using stored calendar evidence."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic

from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.models import CalendarImport
from services.backtesting.storage import lock_identity
from services.news.evaluation import NewsAssessment
from services.news.repository import StoredCalendarProvider
from services.news.risk import FrozenCalendarProvider, prepare_calendar_risk
from services.news.schemas import NewsPolicy
from services.risk_engine.schemas import (
    AccountEvidence,
    ContractEvidence,
    MarketEvidence,
    PositionBook,
    ProposedOrder,
    RiskResult,
    StrategyEvidence,
)
from services.risk_engine.service import PersistentRiskManager


def assess_with_calendar(
    manager: PersistentRiskManager,
    order: ProposedOrder,
    account: AccountEvidence | None,
    positions: PositionBook | None,
    market: MarketEvidence | None,
    contract: ContractEvidence | None,
    strategy: StrategyEvidence | None,
    *,
    archive: Path,
    source: str = "manual_calendar",
    now: datetime,
    policy: NewsPolicy | None = None,
) -> RiskResult:
    if now.utcoffset() is None:
        raise ValueError("Risk decision clock must be aware")
    now = now.astimezone(UTC)
    started = monotonic()
    evidence = None
    assessment = NewsAssessment(
        restricted=True,
        action="AVOID_NEWS",
        reason_codes=("CALENDAR_PROVIDER_UNAVAILABLE_OR_INVALID",),
        currencies=(),
        checked_at=now,
        policy=policy or NewsPolicy(),
    )
    bound_id = None
    bound_sha = None
    if contract is not None:
        try:
            snapshot, bound_id, bound_sha = StoredCalendarProvider(
                manager.engine, archive, source=source
            ).bound_snapshot(at=now)
        except Exception:
            pass  # Persist a rejected risk decision below; never manufacture a snapshot.
        else:
            prepared = prepare_calendar_risk(
                FrozenCalendarProvider(snapshot),
                contract=contract,
                market=market,
                config=manager.config,
                now=now,
                policy=policy,
                import_id=bound_id,
                artifact_sha256=bound_sha,
            )
            evidence, assessment = prepared.evidence, prepared.assessment

    def guard(session: Session, checked_at: datetime) -> bool:
        # Same source lock as imports. Only a bounded metadata query occurs under risk locks.
        lock_identity(session, "calendar-source:" + source)
        latest = session.execute(
            select(
                CalendarImport.id,
                CalendarImport.validation_status,
                CalendarImport.artifact_sha256,
                CalendarImport.imported_at,
            )
            .where(CalendarImport.source == source)
            .order_by(CalendarImport.id.desc())
            .limit(1)
        ).first()
        return (
            latest is not None
            and latest.id == bound_id
            and latest.validation_status == "ACCEPTED"
            and latest.artifact_sha256 == bound_sha
            and latest.imported_at <= checked_at
        )

    return manager.assess(
        order,
        account,
        positions,
        market,
        evidence,
        contract,
        strategy,
        now=now + timedelta(seconds=monotonic() - started),
        calendar_guard=guard,
        calendar_assessment=assessment,
    )
