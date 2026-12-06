"""Pure currency-relevant calendar checks; no order, account or position mutation."""

from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import Field

from services.market_data.schemas import FIAT_CURRENCIES, StrictModel
from services.news.providers import CalendarProvider
from services.news.schemas import CalendarEvent, CalendarSnapshot, NewsPolicy


class NewsAssessment(StrictModel):
    restricted: bool
    action: Literal["AVOID_NEWS", "WAIT_FOR_STABILIZATION"] | None
    reason_codes: tuple[str, ...]
    relevant_event_ids: tuple[str, ...] = ()
    currencies: tuple[str, ...]
    source: str | None = None
    checked_at: datetime
    execution_eligible: Literal[False] = False
    existing_position_action: Literal["NONE"] = "NONE"
    policy: NewsPolicy = Field(default_factory=NewsPolicy)


def assess_news(
    provider: CalendarProvider,
    *,
    base_currency: str,
    quote_currency: str,
    now: datetime,
    policy: NewsPolicy | None = None,
    spread_abnormal: bool | None = None,
    volatility_abnormal: bool | None = None,
) -> NewsAssessment:
    if now.utcoffset() is None:
        raise ValueError("News decision clock must be aware")
    now = now.astimezone(UTC)
    policy = policy or NewsPolicy()
    relevant = tuple(sorted({base_currency, quote_currency, *policy.broad_risk_currencies}))

    def result(
        codes: list[str],
        ids: list[str] | None = None,
        source: str | None = None,
        action: Literal["AVOID_NEWS", "WAIT_FOR_STABILIZATION"] | None = "AVOID_NEWS",
    ) -> NewsAssessment:
        return NewsAssessment(
            restricted=bool(codes),
            action=action,
            reason_codes=tuple(dict.fromkeys(codes)) or ("CALENDAR_POLICY_CLEAR",),
            relevant_event_ids=tuple(sorted(set(ids or []))),
            currencies=relevant,
            source=source,
            checked_at=now,
            policy=policy,
        )

    if base_currency == quote_currency or any(c not in FIAT_CURRENCIES for c in relevant):
        return result(["UNSUPPORTED_INSTRUMENT_CURRENCIES"])
    try:
        supplied = provider.snapshot(at=now)
        snapshot = CalendarSnapshot.model_validate(
            supplied.model_dump() if isinstance(supplied, CalendarSnapshot) else supplied
        )
    except Exception:
        return result(["CALENDAR_PROVIDER_UNAVAILABLE_OR_INVALID"])
    reasons = []
    if (
        not snapshot.rights_confirmed
        or not snapshot.source_verified_attested
        or not snapshot.coverage_complete_attested
    ):
        reasons.append("CALENDAR_PROVENANCE_OR_COVERAGE_UNVERIFIED")
    if (
        snapshot.retrieved_at > now
        or (now - snapshot.retrieved_at).total_seconds() > policy.maximum_age_seconds
        or snapshot.valid_until <= now
    ):
        reasons.append("CALENDAR_STALE_OR_FUTURE")
    if (
        not set(relevant) <= set(snapshot.currencies)
        or snapshot.coverage_start > now - timedelta(seconds=policy.post_seconds)
        or snapshot.coverage_end <= now + timedelta(seconds=policy.pre_seconds)
    ):
        reasons.append("CALENDAR_COVERAGE_INSUFFICIENT")
    if reasons:
        return result(reasons, source=snapshot.source)
    latest: dict[str, CalendarEvent] = {}
    for event in snapshot.events:
        if event.event_id not in latest or event.revision > latest[event.event_id].revision:
            latest[event.event_id] = event
    ids = []
    for event in latest.values():
        if event.currency not in relevant:
            continue
        code = None
        if event.release_status == "CANCELLED" and event.state_verified:
            continue
        if event.scheduled_at is None or event.release_status in {"DELAYED", "UNKNOWN"}:
            code = "RELEVANT_RELEASE_TIME_OR_STATE_UNKNOWN"
        elif event.release_status in {"RELEASED", "CANCELLED"} and not event.state_verified:
            code = "RELEASE_STATE_UNVERIFIED"
        elif event.scheduled_at <= now and (
            event.release_status != "RELEASED" or not event.state_verified
        ):
            code = "PASSED_RELEASE_UNVERIFIED"
        elif event.impact in policy.restricted_impacts or event.impact == "UNKNOWN":
            if event.release_status == "RELEASED" and event.state_verified:
                if event.released_at is not None and now <= event.released_at + timedelta(
                    seconds=policy.post_seconds
                ):
                    code = "POST_NEWS_WINDOW"
            elif (
                event.scheduled_at - timedelta(seconds=policy.pre_seconds)
                <= now
                <= event.scheduled_at
            ):
                code = "PRE_NEWS_WINDOW"
        if code:
            reasons.append(code)
            ids.append(event.event_id)
    if reasons:
        return result(reasons, ids, snapshot.source)
    if policy.extend_until_stable and (
        spread_abnormal is not False or volatility_abnormal is not False
    ):
        return result(
            ["MARKET_STABILITY_UNVERIFIED_OR_ABNORMAL"],
            source=snapshot.source,
            action="WAIT_FOR_STABILIZATION",
        )
    return result([], source=snapshot.source, action=None)
