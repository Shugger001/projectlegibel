"""Read-only manual calendar availability and currency-specific restrictions."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from services.news.evaluation import NewsAssessment, assess_news
from services.news.repository import StoredCalendarProvider, latest_import, read_snapshot
from services.news.schemas import NewsPolicy


def create_calendar_router(engine: Engine, archive: Path) -> APIRouter:
    router = APIRouter(prefix="/api/calendar", tags=["calendar restrictions"])

    @router.get("/status")
    def status(
        source: str = Query(default="manual_calendar", min_length=1, max_length=80),
    ) -> dict[str, Any]:
        now = datetime.now(UTC)
        try:
            with Session(engine) as session:
                row = latest_import(session, source=source, at=now)
                result: dict[str, Any] = {
                    "source": source,
                    "status": "MISSING",
                    "latest_import_id": None,
                    "failure_code": None,
                    "event_count": None,
                    "checked_at": now,
                    "execution_eligible": False,
                }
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
                    or (now - snapshot.retrieved_at).total_seconds()
                    > NewsPolicy().maximum_age_seconds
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
        except Exception:
            raise HTTPException(
                503, "Calendar status unavailable; new entries must remain blocked"
            ) from None

    @router.get("/assessment", response_model=NewsAssessment)
    def assessment(
        base: str = Query(min_length=3, max_length=3),
        quote: str = Query(min_length=3, max_length=3),
        source: str = Query(default="manual_calendar", min_length=1, max_length=80),
    ) -> NewsAssessment:
        return assess_news(
            StoredCalendarProvider(engine, archive, source=source),
            base_currency=base,
            quote_currency=quote,
            now=datetime.now(UTC),
        )

    return router
