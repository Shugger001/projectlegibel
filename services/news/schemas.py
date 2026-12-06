from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import Field, StrictBool, model_validator

from services.market_data.schemas import FIAT_CURRENCIES, StrictModel, UTCStamp

Impact = Literal["LOW", "MEDIUM", "HIGH", "UNKNOWN"]


class CalendarEvent(StrictModel):
    event_id: str = Field(min_length=1, max_length=100)
    revision: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=500)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    scheduled_at: UTCStamp | None
    original_source_time: str = Field(min_length=1, max_length=100)
    source_timezone: str | None = Field(default=None, max_length=80)
    impact: Impact
    forecast: str | None = Field(default=None, max_length=100)
    previous: str | None = Field(default=None, max_length=100)
    actual: str | None = Field(default=None, max_length=100)
    release_status: Literal["SCHEDULED", "RELEASED", "CANCELLED", "DELAYED", "UNKNOWN"]
    state_verified: StrictBool = False
    released_at: UTCStamp | None = None
    known_at: UTCStamp

    @model_validator(mode="after")
    def coherent(self) -> "CalendarEvent":
        if self.source_timezone is not None:
            try:
                ZoneInfo(self.source_timezone)
            except (KeyError, ValueError) as exc:
                raise ValueError("Use a known IANA source timezone") from exc
        if self.release_status != "RELEASED" and (
            self.actual is not None or self.released_at is not None
        ):
            raise ValueError("Actual/released time requires an explicitly released event")
        if self.release_status == "RELEASED" and (
            self.released_at is None or self.released_at > self.known_at
        ):
            raise ValueError("Released events require a release time known by the observation")
        return self


class CalendarSnapshot(StrictModel):
    source: str = Field(min_length=1, max_length=80)
    permission_reference: str = Field(min_length=1, max_length=2000)
    rights_confirmed: StrictBool = False
    source_verified_attested: StrictBool = False
    coverage_complete_attested: StrictBool = False
    currencies: tuple[str, ...] = Field(min_length=1, max_length=30)
    coverage_start: UTCStamp
    coverage_end: UTCStamp
    retrieved_at: UTCStamp
    valid_until: UTCStamp
    events: tuple[CalendarEvent, ...] = Field(max_length=10000)

    @model_validator(mode="after")
    def coherent(self) -> "CalendarSnapshot":
        if self.coverage_end <= self.coverage_start or self.valid_until <= self.retrieved_at:
            raise ValueError("Positive coverage and freshness windows are required")
        if not self.permission_reference.strip() or not self.source.strip():
            raise ValueError("Source and permission provenance are required")
        if len(set(self.currencies)) != len(self.currencies) or any(
            c not in FIAT_CURRENCIES for c in self.currencies
        ):
            raise ValueError("Use unique supported calendar currencies")
        seen = set()
        revisions: dict[str, list[CalendarEvent]] = {}
        for event in self.events:
            key = (event.event_id, event.revision)
            if (
                key in seen
                or event.known_at > self.retrieved_at
                or event.currency not in self.currencies
            ):
                raise ValueError("Duplicate revision, future observation or uncovered currency")
            if (
                event.scheduled_at is not None
                and not self.coverage_start <= event.scheduled_at < self.coverage_end
            ):
                raise ValueError("Scheduled events must fall inside declared snapshot coverage")
            seen.add(key)
            revisions.setdefault(event.event_id, []).append(event)
        for values in revisions.values():
            ordered = sorted(values, key=lambda e: e.revision)
            if any(a.known_at > b.known_at for a, b in zip(ordered, ordered[1:])):
                raise ValueError("Event revisions cannot move knowledge backwards")
        return self


class NewsPolicy(StrictModel):
    pre_seconds: int = Field(default=1800, ge=0, le=86400)
    post_seconds: int = Field(default=900, ge=0, le=86400)
    maximum_age_seconds: int = Field(default=900, ge=1, le=3600)
    restricted_impacts: tuple[Impact, ...] = Field(
        default=("HIGH", "UNKNOWN"), min_length=1, max_length=4
    )
    extend_until_stable: bool = True
    broad_risk_currencies: tuple[str, ...] = ()

    @model_validator(mode="after")
    def currencies_valid(self) -> "NewsPolicy":
        if len(set(self.restricted_impacts)) != len(self.restricted_impacts):
            raise ValueError("Use unique impact restrictions")
        if any(c not in FIAT_CURRENCIES for c in self.broad_risk_currencies):
            raise ValueError("Unsupported broader-risk currency")
        return self
