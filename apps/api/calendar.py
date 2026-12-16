"""Read-only manual calendar availability and currency-specific restrictions."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from services.news.evaluation import NewsAssessment, assess_news
from services.news.repository import StoredCalendarProvider
from services.news.status import source_status


def create_calendar_router(engine: Engine, archive: Path) -> APIRouter:
    router = APIRouter(prefix="/api/calendar", tags=["calendar restrictions"])

    @router.get("/status")
    def status(
        source: str = Query(default="manual_calendar", min_length=1, max_length=80),
    ) -> dict[str, Any]:
        now = datetime.now(UTC)
        try:
            with Session(engine) as session:
                return source_status(session, archive, source=source, now=now)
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
