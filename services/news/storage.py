"""Immutable permitted snapshots, revision consistency, and durable failed attempts."""

import hashlib
import os
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import select, tuple_
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from apps.api.dashboard import require_schema
from apps.api.models import AuditRecord, CalendarImport, NewsEvent, SystemEvent
from services.backtesting.storage import lock_identity
from services.news.schemas import CalendarEvent, CalendarSnapshot


@dataclass(frozen=True)
class CalendarImportResult:
    import_id: int
    status: str
    failure_code: str | None
    event_count: int


def semantic_fields(event: CalendarEvent) -> dict[str, object]:
    return {
        "title": event.title,
        "currency": event.currency,
        "scheduled_at": event.scheduled_at,
        "original_source_time": event.original_source_time,
        "source_timezone": event.source_timezone,
        "impact": event.impact,
        "forecast": event.forecast,
        "previous": event.previous,
        "actual": event.actual,
        "release_status": event.release_status,
        "known_at": event.known_at,
        "released_at": event.released_at,
        "state_verified": event.state_verified,
    }


def write_artifact(archive: Path, raw: bytes, digest: str) -> None:
    archive.mkdir(parents=True, exist_ok=True)
    target = archive / f"{digest}.json"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=archive, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, target)
        except FileExistsError:
            if target.read_bytes() != raw:
                raise ValueError("Calendar artifact integrity failure") from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def import_snapshot(
    engine: Engine, *, source: str, raw: bytes, expected_sha256: str, archive: Path, now: datetime
) -> CalendarImportResult:
    if (
        now.utcoffset() is None
        or not source.strip()
        or len(source) > 80
        or len(raw) > 10 * 1024 * 1024
    ):
        raise ValueError("Use an aware clock, bounded source and snapshot")
    now = now.astimezone(UTC)
    digest = hashlib.sha256(raw).hexdigest()
    failure = None
    snapshot = None
    if digest != expected_sha256:
        failure = "CONTENT_HASH_MISMATCH"
    else:
        try:
            snapshot = CalendarSnapshot.model_validate_json(raw)
            if snapshot.source != source:
                failure = "SOURCE_IDENTITY_MISMATCH"
            elif not snapshot.rights_confirmed:
                failure = "SOURCE_USAGE_RIGHTS_UNCONFIRMED"
            elif snapshot.retrieved_at > now:
                failure = "FUTURE_RETRIEVAL"
        except ValidationError:
            failure = "SNAPSHOT_SCHEMA_INVALID"
    with Session(engine) as session:
        require_schema(session)
        lock_identity(session, "calendar-source:" + source)
        previous = session.scalar(
            select(CalendarImport)
            .where(CalendarImport.source == source, CalendarImport.validation_status == "ACCEPTED")
            .order_by(CalendarImport.id.desc())
            .limit(1)
        )
        rows: list[NewsEvent] = []
        if failure is None and snapshot is not None:
            if (
                previous is not None
                and previous.retrieved_at is not None
                and snapshot.retrieved_at < previous.retrieved_at
            ):
                failure = "SNAPSHOT_RETRIEVAL_ROLLBACK"
            incoming_ids = {event.event_id for event in snapshot.events}
            rows = list(
                session.scalars(
                    select(NewsEvent).where(
                        NewsEvent.source == source,
                        tuple_(NewsEvent.source_event_id, NewsEvent.revision).in_(
                            [(event.event_id, event.revision) for event in snapshot.events]
                        ),
                    )
                )
            )
            existing = {(row.source_event_id, row.revision): row for row in rows}
            latest_rows = list(
                session.scalars(
                    select(NewsEvent)
                    .where(NewsEvent.source == source, NewsEvent.source_event_id.in_(incoming_ids))
                    .ext(distinct_on(NewsEvent.source_event_id))
                    .order_by(NewsEvent.source_event_id, NewsEvent.revision.desc())
                )
            )
            maximums = {row.source_event_id: row.revision for row in latest_rows}
            latest_by_id = {row.source_event_id: row for row in latest_rows}
            for incoming in snapshot.events:
                prior = latest_by_id.get(incoming.event_id)
                if (
                    prior is not None
                    and incoming.revision > prior.revision
                    and (prior.known_at is None or incoming.known_at < prior.known_at)
                ):
                    failure = "EVENT_KNOWLEDGE_ROLLBACK"
            incoming_max: dict[str, int] = {}
            for event in snapshot.events:
                incoming_max[event.event_id] = max(
                    incoming_max.get(event.event_id, 0), event.revision
                )
                stored = existing.get((event.event_id, event.revision))
                if stored is not None and any(
                    getattr(stored, key) != value for key, value in semantic_fields(event).items()
                ):
                    failure = "CONFLICTING_EVENT_REVISION"
            if any(incoming_max[key] < value for key, value in maximums.items()):
                failure = "EVENT_REVISION_ROLLBACK"
            if previous is not None and previous.payload is not None:
                old = CalendarSnapshot.model_validate(previous.payload)
                latest: dict[str, CalendarEvent] = {}
                for event in old.events:
                    if (
                        event.event_id not in latest
                        or event.revision > latest[event.event_id].revision
                    ):
                        latest[event.event_id] = event
                for event in latest.values():
                    if (
                        event.event_id not in incoming_ids
                        and (
                            event.scheduled_at is None
                            or snapshot.coverage_start <= event.scheduled_at < snapshot.coverage_end
                        )
                        and not (
                            event.state_verified
                            and event.release_status in {"RELEASED", "CANCELLED"}
                        )
                    ):
                        failure = "UNRESOLVED_EVENT_DISAPPEARED"
        accepted = failure is None and snapshot is not None
        if accepted:
            try:
                write_artifact(archive, raw, digest)
            except (OSError, ValueError):
                accepted = False
                failure = "ARTIFACT_STORAGE_FAILED"
        if accepted:
            assert snapshot is not None
            existing = {(row.source_event_id, row.revision): row for row in rows}
            for event in snapshot.events:
                projected = existing.get((event.event_id, event.revision))
                fields = semantic_fields(event)
                if projected is None:
                    projected = NewsEvent(
                        source=source,
                        source_event_id=event.event_id,
                        revision=event.revision,
                        **fields,
                    )
                    session.add(projected)
                projected.retrieved_at = snapshot.retrieved_at
                projected.valid_until = snapshot.valid_until
                projected.validation_status = (
                    "DECLARED_VALIDATED"
                    if snapshot.source_verified_attested and snapshot.coverage_complete_attested
                    else "UNVERIFIED"
                )
        row_import = CalendarImport(
            source=source,
            artifact_sha256=digest,
            imported_at=now,
            retrieved_at=snapshot.retrieved_at if accepted and snapshot is not None else None,
            validation_status="ACCEPTED" if accepted else "REJECTED",
            failure_code=failure,
            payload=snapshot.model_dump(mode="json") if accepted and snapshot is not None else None,
        )
        session.add(row_import)
        session.flush()
        session.add(
            AuditRecord(
                actor="manual_calendar_import",
                action="CALENDAR_IMPORT_ACCEPTED" if accepted else "CALENDAR_IMPORT_REJECTED",
                target=f"calendar-import:{row_import.id}",
                explanation="Rights-attested local snapshot recorded; source attestations are not independent authentication."
                if accepted
                else f"Snapshot rejected: {failure}. No calendar events published.",
            )
        )
        session.add(
            SystemEvent(
                code="CALENDAR_IMPORTED" if accepted else "CALENDAR_IMPORT_BLOCKED",
                message=f"Calendar import {row_import.id}: {'ACCEPTED' if accepted else failure}; execution remains locked.",
            )
        )
        session.commit()
        return CalendarImportResult(
            row_import.id,
            row_import.validation_status,
            failure,
            len(snapshot.events) if accepted and snapshot is not None else 0,
        )
