"""Synthetic TEST_ONLY fixtures. Never imported into the development database."""

import csv
import io
from datetime import UTC, datetime, timedelta

from services.market_data.schemas import Manifest

START = datetime(2026, 11, 2, 12, tzinfo=UTC)
NOW = START + timedelta(hours=1)


def manifest(**overrides: object) -> Manifest:
    return Manifest.model_validate(
        {
            "source": "TEST_ONLY",
            "source_reference": "Synthetic unit/integration fixture, not broker data",
            "usage_rights": "Generated only for automated tests",
            "rights_confirmed": True,
            "symbol": "TEST_EURUSD",
            "base_currency": "EUR",
            "quote_currency": "USD",
            "kind": "CANDLES",
            "price_basis": "BID_ASK",
            "timeframe": "M1",
            "source_timezone": "UTC",
            "session_timezone": "UTC",
            "sessions": [{"weekday": 0, "start_minute": 0, "end_minute": 1440}],
            "period_start": START,
            "period_end": START + timedelta(minutes=3),
            "retrieved_at": NOW,
            "availability_basis": "SOURCE_REPORTED",
            **overrides,
        }
    )


def candles() -> list[dict[str, str]]:
    rows = []
    for i in range(3):
        at = START + timedelta(minutes=i)
        rows.append(
            {
                "opened_at": at.isoformat(),
                "available_at": (at + timedelta(minutes=1)).isoformat(),
                "completed": "true",
                "bid_open": "1.1000",
                "bid_high": "1.1002",
                "bid_low": "1.0998",
                "bid_close": "1.1001",
                "ask_open": "1.1002",
                "ask_high": "1.1004",
                "ask_low": "1.1000",
                "ask_close": "1.1003",
            }
        )
    return rows


def ticks() -> list[dict[str, str]]:
    return [
        {
            "observed_at": (START + timedelta(seconds=i)).isoformat(),
            "available_at": (START + timedelta(seconds=i)).isoformat(),
            "bid": "1.1000",
            "ask": "1.1002",
        }
        for i in (0, 30, 59)
    ]


def csv_bytes(rows: list[dict[str, str]]) -> bytes:
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()
