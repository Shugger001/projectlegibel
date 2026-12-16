"""Read-only calendar source observation. Does not fetch a live feed or approve trading."""

from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from services.news.repository import latest_import, read_snapshot
from services.news.schemas import NewsPolicy


def source_status(
    session: Session,
    archive: Path,
    *,
    source: str,
    now: datetime,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "source": source,
        "status": "MISSING",
        "latest_import_id": None,
        "failure_code": None,
        "event_count": None,
        "checked_at": now,
        "execution_eligible": False,
    }
    row = latest_import(session, source=source, at=now)
    if row is None:
        return result
    result.update(
        latest_import_id=row.id,
        import_status=row.validation_status,
        artifact_sha256=row.artifact_sha256,
        retrieved_at=row.retrieved_at,
        failure_code=row.failure_code,
    )
    if row.validation_status != "ACCEPTED":
        result["status"] = "REJECTED"
        return result
    try:
        snapshot = read_snapshot(row, archive)
    except Exception:
        result.update(
            status="CORRUPT_OR_UNAVAILABLE",
            failure_code="CALENDAR_ARTIFACT_UNAVAILABLE",
        )
        return result
    result.update(
        event_count=len(snapshot.events),
        valid_until=snapshot.valid_until,
        coverage_start=snapshot.coverage_start,
        coverage_end=snapshot.coverage_end,
    )
    if (
        snapshot.retrieved_at > now
        or (now - snapshot.retrieved_at).total_seconds() > NewsPolicy().maximum_age_seconds
        or snapshot.valid_until <= now
    ):
        result["status"] = "STALE_OR_FUTURE"
    elif (
        not snapshot.source_verified_attested
        or not snapshot.coverage_complete_attested
        or not snapshot.rights_confirmed
    ):
        result["status"] = "UNVERIFIED"
    else:
        result["status"] = "AVAILABLE_MANUAL_SNAPSHOT"
    return result
