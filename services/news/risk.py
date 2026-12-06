"""Calendar-derived risk inputs. Stability and news deadlines are bound to one snapshot."""

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from services.news.evaluation import NewsAssessment, assess_news
from services.news.providers import CalendarProvider
from services.news.schemas import CalendarEvent, CalendarSnapshot, NewsPolicy
from services.risk_engine.schemas import ContractEvidence, MarketEvidence, NewsEvidence, RiskConfig


@dataclass(frozen=True)
class FrozenCalendarProvider:
    value: CalendarSnapshot

    def snapshot(self, *, at: datetime) -> CalendarSnapshot:
        return self.value


@dataclass(frozen=True)
class CalendarRiskInput:
    assessment: NewsAssessment
    evidence: NewsEvidence | None


def prepare_calendar_risk(
    provider: CalendarProvider,
    *,
    contract: ContractEvidence,
    market: MarketEvidence | None,
    config: RiskConfig,
    now: datetime,
    policy: NewsPolicy | None = None,
    import_id: int | None = None,
    artifact_sha256: str | None = None,
) -> CalendarRiskInput:
    if now.utcoffset() is None:
        raise ValueError("Calendar risk clock must be aware")
    now = now.astimezone(UTC)
    policy = policy or NewsPolicy()
    try:
        supplied = provider.snapshot(at=now)
        snapshot = CalendarSnapshot.model_validate(supplied.model_dump())
    except Exception:
        assessment = NewsAssessment(
            restricted=True,
            action="AVOID_NEWS",
            reason_codes=("CALENDAR_PROVIDER_UNAVAILABLE_OR_INVALID",),
            currencies=tuple(
                sorted(
                    {contract.base_currency, contract.quote_currency, *policy.broad_risk_currencies}
                )
            ),
            checked_at=now,
            policy=policy,
        )
        return CalendarRiskInput(assessment, None)
    effective_age = min(policy.maximum_age_seconds, config.news_max_age_seconds)
    deadlines = [
        snapshot.valid_until,
        snapshot.retrieved_at + timedelta(seconds=effective_age),
        snapshot.coverage_end - timedelta(seconds=policy.pre_seconds),
    ]
    stable = (
        market is not None
        and market.symbol == contract.symbol
        and contract.broker_reported
        and market.observed_at <= market.available_at <= now
        and (now - market.observed_at).total_seconds() <= config.quote_max_age_seconds
        and contract.observed_at <= now
        and (now - contract.observed_at).total_seconds() <= config.spec_max_age_seconds
        and market.session_open
    )
    spread_abnormal = None
    volatility_abnormal = None
    if stable and market is not None:
        spread_abnormal = (market.ask - market.bid) / contract.tick_size > config.max_spread_ticks
        volatility_abnormal = market.abnormal_volatility
        deadlines.extend(
            [
                market.observed_at + timedelta(seconds=config.quote_max_age_seconds),
                contract.observed_at + timedelta(seconds=config.spec_max_age_seconds),
            ]
        )
    assessment = assess_news(
        FrozenCalendarProvider(snapshot),
        base_currency=contract.base_currency,
        quote_currency=contract.quote_currency,
        now=now,
        policy=policy,
        spread_abnormal=spread_abnormal,
        volatility_abnormal=volatility_abnormal,
    )
    latest: dict[str, CalendarEvent] = {}
    for event in snapshot.events:
        if event.event_id not in latest or event.revision > latest[event.event_id].revision:
            latest[event.event_id] = event
    for event in latest.values():
        if (
            event.currency not in assessment.currencies
            or event.scheduled_at is None
            or event.release_status != "SCHEDULED"
        ):
            continue
        boundary = (
            event.scheduled_at - timedelta(seconds=policy.pre_seconds)
            if event.impact in policy.restricted_impacts or event.impact == "UNKNOWN"
            else event.scheduled_at
        )
        if boundary > now:
            deadlines.append(boundary)
    expiry = min(deadlines)
    if snapshot.retrieved_at > now:
        return CalendarRiskInput(assessment, None)
    if not assessment.restricted and expiry <= now:
        assessment = assessment.model_copy(
            update={
                "restricted": True,
                "action": "AVOID_NEWS",
                "reason_codes": ("CALENDAR_RISK_LIFETIME_EXPIRED",),
            }
        )
    checked_releases = {
        "CALENDAR_POLICY_CLEAR",
        "PRE_NEWS_WINDOW",
        "POST_NEWS_WINDOW",
        "MARKET_STABILITY_UNVERIFIED_OR_ABNORMAL",
    }
    evidence = NewsEvidence(
        currencies=assessment.currencies,
        coverage_start=snapshot.coverage_start,
        coverage_end=snapshot.coverage_end,
        retrieved_at=snapshot.retrieved_at,
        validated=snapshot.rights_confirmed
        and snapshot.source_verified_attested
        and snapshot.coverage_complete_attested,
        passed_releases_verified=all(code in checked_releases for code in assessment.reason_codes),
        restricted=assessment.restricted,
        source=snapshot.source,
        producer_policy_sha256=hashlib.sha256(policy.model_dump_json().encode()).hexdigest(),
        snapshot_payload_sha256=hashlib.sha256(snapshot.model_dump_json().encode()).hexdigest(),
        snapshot_artifact_sha256=artifact_sha256,
        calendar_import_id=import_id,
        assessed_at=now,
        expires_at=expiry,
        reason_codes=assessment.reason_codes,
    )
    return CalendarRiskInput(assessment, evidence)
