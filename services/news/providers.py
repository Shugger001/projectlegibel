"""No web scraper. Local files require separately established usage rights."""

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Protocol

from services.market_data.store import read_bounded
from services.news.schemas import CalendarSnapshot


class CalendarProvider(Protocol):
    def snapshot(self, *, at: datetime) -> CalendarSnapshot: ...


class ManualCalendarProvider:
    def __init__(self, path: Path, *, expected_sha256: str) -> None:
        self.path = path
        self.expected_sha256 = expected_sha256

    def snapshot(self, *, at: datetime) -> CalendarSnapshot:
        raw = read_bounded(self.path, 10 * 1024 * 1024)
        if hashlib.sha256(raw).hexdigest() != self.expected_sha256:
            raise ValueError("Calendar content hash mismatch")
        return CalendarSnapshot.model_validate_json(raw)
