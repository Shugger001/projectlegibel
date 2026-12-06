import hashlib
from datetime import timedelta

import pytest
from pydantic import ValidationError

from services.news.evaluation import assess_news
from services.news.providers import ManualCalendarProvider
from services.news.schemas import CalendarEvent, CalendarSnapshot, NewsPolicy
from tests.market_helpers import NOW


def event(**changes):
    return CalendarEvent.model_validate(
        {
            "event_id": "TEST_ONLY_1",
            "revision": 1,
            "title": "TEST_ONLY event",
            "currency": "USD",
            "scheduled_at": NOW + timedelta(minutes=10),
            "original_source_time": "TEST_ONLY UTC time",
            "source_timezone": "UTC",
            "impact": "HIGH",
            "release_status": "SCHEDULED",
            "known_at": NOW,
            **changes,
        }
    )


def snapshot(events=(), **changes):
    return CalendarSnapshot.model_validate(
        {
            "source": "TEST_ONLY",
            "permission_reference": "TEST_ONLY synthetic fixtures",
            "rights_confirmed": True,
            "source_verified_attested": True,
            "coverage_complete_attested": True,
            "currencies": ("EUR", "USD", "JPY"),
            "coverage_start": NOW - timedelta(days=1),
            "coverage_end": NOW + timedelta(days=1),
            "retrieved_at": NOW,
            "valid_until": NOW + timedelta(minutes=15),
            "events": events,
            **changes,
        }
    )


class TestProvider:
    __test__ = False

    def __init__(self, value):
        self.value = value

    def snapshot(self, *, at):
        return self.value


def assess(value=None, **changes):
    return assess_news(
        TestProvider(snapshot() if value is None else value),
        base_currency="EUR",
        quote_currency="USD",
        now=NOW,
        spread_abnormal=False,
        volatility_abnormal=False,
        **changes,
    )


def test_currency_relevance_and_configured_broader_risk():
    value = snapshot((event(currency="JPY"),))
    assert not assess(value).restricted
    assert assess(value, policy=NewsPolicy(broad_risk_currencies=("JPY",))).restricted
    assert assess(snapshot((event(),))).reason_codes == ("PRE_NEWS_WINDOW",)


def test_fresh_empty_complete_snapshot_is_not_invented_missing_coverage():
    clear = assess()
    assert not clear.restricted and clear.action is None
    assert not clear.execution_eligible and clear.existing_position_action == "NONE"
    assert assess(snapshot(coverage_complete_attested=False)).restricted
    assert assess(snapshot(rights_confirmed=False)).restricted


def test_missing_stale_future_and_insufficient_snapshots_block():
    for changes in (
        {"retrieved_at": NOW - timedelta(minutes=16)},
        {"retrieved_at": NOW + timedelta(seconds=1)},
        {"retrieved_at": NOW - timedelta(minutes=1), "valid_until": NOW},
        {"currencies": ("USD",)},
        {"coverage_end": NOW + timedelta(minutes=30)},
    ):
        assert assess(snapshot(**changes)).restricted

    class FailedProvider:
        def snapshot(self, *, at):
            raise OSError("TEST_ONLY")

    assert assess_news(
        FailedProvider(), base_currency="EUR", quote_currency="USD", now=NOW
    ).restricted


def test_pre_and_post_window_boundaries_and_verified_delayed_release():
    assert assess(snapshot((event(scheduled_at=NOW + timedelta(minutes=30)),))).restricted
    assert not assess(
        snapshot((event(scheduled_at=NOW + timedelta(minutes=30, seconds=1)),))
    ).restricted
    released = event(
        scheduled_at=NOW - timedelta(hours=1),
        release_status="RELEASED",
        released_at=NOW - timedelta(minutes=15),
        state_verified=True,
    )
    assert assess(snapshot((released,))).reason_codes == ("POST_NEWS_WINDOW",)
    older = released.model_copy(update={"released_at": NOW - timedelta(minutes=15, seconds=1)})
    assert not assess(snapshot((older,))).restricted


def test_passed_release_never_assumed_to_have_occurred():
    overdue = event(scheduled_at=NOW - timedelta(hours=4))
    assert assess(snapshot((overdue,))).reason_codes == ("PASSED_RELEASE_UNVERIFIED",)
    cancelled = overdue.model_copy(update={"release_status": "CANCELLED", "state_verified": True})
    assert not assess(snapshot((cancelled,))).restricted


def test_latest_rescheduling_revision_supersedes_old_time():
    original = event(known_at=NOW - timedelta(minutes=5))
    moved = event(revision=2, scheduled_at=NOW + timedelta(hours=3))
    assert not assess(snapshot((original, moved))).restricted
    with pytest.raises(ValidationError, match="Duplicate"):
        snapshot((original, original))


def test_unknown_time_and_market_instability_block_without_closing_positions():
    assert assess(snapshot((event(scheduled_at=None),))).restricted
    report = assess_news(
        TestProvider(snapshot()), base_currency="EUR", quote_currency="USD", now=NOW
    )
    assert report.action == "WAIT_FOR_STABILIZATION" and report.existing_position_action == "NONE"


def test_manual_provider_hash_and_schema_validation(tmp_path):
    path = tmp_path / "calendar.json"
    path.write_text(snapshot((event(),)).model_dump_json())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    provider = ManualCalendarProvider(path, expected_sha256=digest)
    assert provider.snapshot(at=NOW).events[0].actual is None
    path.write_text("changed")
    report = assess_news(provider, base_currency="EUR", quote_currency="USD", now=NOW)
    assert report.restricted and report.reason_codes == (
        "CALENDAR_PROVIDER_UNAVAILABLE_OR_INVALID",
    )


def test_forecasts_are_not_released_actuals_and_non_utc_is_rejected():
    with pytest.raises(ValidationError, match="Actual"):
        event(actual="invented")
    with pytest.raises(ValidationError, match="UTC"):
        event(scheduled_at="2026-11-07T10:00:00+01:00")
