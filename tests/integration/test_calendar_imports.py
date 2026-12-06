import hashlib
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from apps.api.config import Settings
from apps.api.main import create_app
from apps.api.models import AuditRecord, CalendarImport, NewsEvent, SystemEvent
from services.news.repository import StoredCalendarProvider
from services.news.storage import import_snapshot
from tests.market_helpers import NOW
from tests.unit.test_news import event, snapshot

pytestmark = pytest.mark.integration


@pytest.fixture
def environment(database, tmp_path):
    engine, url = database
    source = "TEST_ONLY_CALENDAR_IMPORT"
    yield engine, url, tmp_path, source
    with Session(engine) as session:
        ids = list(
            session.scalars(select(CalendarImport.id).where(CalendarImport.source == source))
        )
        for identifier in ids:
            session.execute(
                delete(AuditRecord).where(AuditRecord.target == f"calendar-import:{identifier}")
            )
            session.execute(
                delete(SystemEvent).where(
                    SystemEvent.message.like(f"Calendar import {identifier}:%")
                )
            )
        session.execute(delete(CalendarImport).where(CalendarImport.source == source))
        session.execute(delete(NewsEvent).where(NewsEvent.source == source))
        session.commit()


def load(environment, value, now=NOW):
    engine, _, archive, source = environment
    raw = value.model_dump_json().encode() if not isinstance(value, bytes) else value
    return import_snapshot(
        engine,
        source=source,
        raw=raw,
        expected_sha256=hashlib.sha256(raw).hexdigest(),
        archive=archive,
        now=now,
    )


def test_import_preserves_unknowns_and_repeat_does_not_duplicate_revisions(environment):
    engine, url, archive, source = environment
    value = snapshot((event(scheduled_at=None),), source=source)
    result = load(environment, value)
    assert result.status == "ACCEPTED" and result.event_count == 1
    assert load(environment, value).status == "ACCEPTED"
    with Session(engine) as session:
        rows = list(session.scalars(select(NewsEvent).where(NewsEvent.source == source)))
        assert len(rows) == 1
        assert rows[0].scheduled_at is None and rows[0].actual is None
    provider = StoredCalendarProvider(engine, archive, source=source)
    assert provider.snapshot(at=NOW).events[0].scheduled_at is None
    with TestClient(
        create_app(Settings(_env_file=None, database_url=url), engine, calendar_archive=archive)
    ) as client:
        status = client.get("/api/calendar/status", params={"source": source})
        assert status.status_code == 200 and status.json()["status"] == "STALE_OR_FUTURE"
        assert status.json()["execution_eligible"] is False
        assessment = client.get(
            "/api/calendar/assessment", params={"source": source, "base": "EUR", "quote": "USD"}
        )
        assert assessment.status_code == 200 and assessment.json()["restricted"] is True
        assert assessment.json()["existing_position_action"] == "NONE"


def test_rejected_latest_attempt_blocks_previous_valid_snapshot(environment):
    engine, _, archive, source = environment
    load(environment, snapshot((event(),), source=source))
    bad = load(environment, b"invalid json", now=NOW + timedelta(seconds=1))
    assert bad.status == "REJECTED" and bad.failure_code == "SNAPSHOT_SCHEMA_INVALID"
    with pytest.raises(ValueError, match="rejected"):
        StoredCalendarProvider(engine, archive, source=source).snapshot(
            at=NOW + timedelta(seconds=2)
        )
    with Session(engine) as session:
        assert len(list(session.scalars(select(NewsEvent).where(NewsEvent.source == source)))) == 1


def test_conflicts_disappearance_and_revision_rollback_rejected(environment):
    _, _, _, source = environment
    original = snapshot((event(),), source=source)
    assert load(environment, original).status == "ACCEPTED"
    changed = snapshot((event(forecast="changed without revision"),), source=source)
    assert load(environment, changed).failure_code == "CONFLICTING_EVENT_REVISION"
    assert load(environment, snapshot(source=source)).failure_code == "UNRESOLVED_EVENT_DISAPPEARED"
    new = snapshot((event(revision=2, scheduled_at=NOW + timedelta(hours=3)),), source=source)
    assert load(environment, new).status == "ACCEPTED"
    assert load(environment, original).failure_code == "EVENT_REVISION_ROLLBACK"


def test_artifact_corruption_and_write_failure_never_publish_clearance(environment, monkeypatch):
    from services.news import storage

    engine, _, archive, source = environment
    value = snapshot(source=source)
    result = load(environment, value)
    assert result.status == "ACCEPTED"
    path = archive / f"{hashlib.sha256(value.model_dump_json().encode()).hexdigest()}.json"
    path.write_text("corrupt")
    with pytest.raises(ValueError, match="corrupted"):
        StoredCalendarProvider(engine, archive, source=source).snapshot(at=NOW)

    def fail(*args, **kwargs):
        raise OSError("TEST_ONLY no disk")

    monkeypatch.setattr(storage, "write_artifact", fail)
    failed = load(environment, value, now=NOW + timedelta(seconds=1))
    assert failed.failure_code == "ARTIFACT_STORAGE_FAILED" and failed.status == "REJECTED"


def test_unconfirmed_rights_do_not_publish_events_or_copy_source(environment):
    _, _, archive, source = environment
    result = load(environment, snapshot((event(),), source=source, rights_confirmed=False))
    assert result.status == "REJECTED" and result.failure_code == "SOURCE_USAGE_RIGHTS_UNCONFIRMED"
    assert not list(archive.glob("*.json"))
