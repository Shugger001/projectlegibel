"""Read the latest attempted import; never fall back past a rejected refresh."""

import hashlib
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from apps.api.dashboard import require_schema
from apps.api.models import CalendarImport
from services.market_data.store import read_bounded
from services.news.schemas import CalendarSnapshot


def latest_import(session: Session, *, source: str, at: datetime) -> CalendarImport | None:
    if at.utcoffset() is None:
        raise ValueError("Calendar lookup requires an aware clock")
    require_schema(session)
    return session.scalar(
        select(CalendarImport)
        .where(CalendarImport.source == source, CalendarImport.imported_at <= at.astimezone(UTC))
        .order_by(CalendarImport.id.desc())
        .limit(1)
    )


def read_snapshot(row: CalendarImport, archive: Path) -> CalendarSnapshot:
    if row.validation_status != "ACCEPTED" or row.payload is None:
        raise ValueError("Latest calendar attempt was rejected")
    identity = row.artifact_sha256
    if len(identity) != 64 or any(c not in "0123456789abcdef" for c in identity):
        raise ValueError("Invalid calendar artifact identity")
    raw = read_bounded(archive / f"{identity}.json", 10 * 1024 * 1024)
    if hashlib.sha256(raw).hexdigest() != identity:
        raise ValueError("Calendar artifact is corrupted")
    snapshot = CalendarSnapshot.model_validate_json(raw)
    if (
        snapshot.model_dump(mode="json") != row.payload
        or snapshot.source != row.source
        or snapshot.retrieved_at != row.retrieved_at
    ):
        raise ValueError("Stored calendar payload and artifact disagree")
    return snapshot


class StoredCalendarProvider:
    def __init__(self, engine: Engine, archive: Path, *, source: str) -> None:
        self.engine, self.archive, self.source = engine, archive, source

    def bound_snapshot(self, *, at: datetime) -> tuple[CalendarSnapshot, int, str]:
        with Session(self.engine) as session:
            row = latest_import(session, source=self.source, at=at)
            if row is None:
                raise LookupError("Calendar snapshot missing")
            return read_snapshot(row, self.archive), row.id, row.artifact_sha256

    def snapshot(self, *, at: datetime) -> CalendarSnapshot:
        return self.bound_snapshot(at=at)[0]
