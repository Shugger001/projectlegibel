"""Exact paired M1/M5/M15 summaries, with unresolved edge prices represented as null."""

import hashlib
import json
import os
import sqlite3
import tempfile
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from services.market_data.tick_review import review


def build(path: Path, *, minutes: int = 15) -> dict[str, Any]:
    if type(minutes) is not int or minutes not in (1, 5, 15):
        raise ValueError("Unsupported research timeframe")
    seconds_per_bar = minutes * 60
    diagnostics = review(path)
    candles: list[dict[str, Any]] = []
    bucket: datetime | None = None
    first: datetime | None = None
    last: datetime | None = None
    opening: tuple[Decimal, Decimal] | None = None
    closing: tuple[Decimal, Decimal] | None = None
    opening_conflict = closing_conflict = False
    high_bid = high_ask = Decimal(0)
    low_bid = low_ask = Decimal("Infinity")
    count = 0
    start_sequence = end_sequence = 0
    largest_silence = 0.0

    def finish() -> None:
        if bucket is None or first is None or last is None or opening is None or closing is None:
            return
        candles.append(
            {
                "opened_at": bucket.isoformat(),
                "closed_at": (bucket + timedelta(minutes=minutes)).isoformat(),
                "first_observed_at": first.isoformat(),
                "last_observed_at": last.isoformat(),
                "available_at": None,
                "coverage": "UNVERIFIED",
                "ticks": count,
                "source_sequence_start": start_sequence,
                "source_sequence_end": end_sequence,
                "bid_open": None if opening_conflict else str(opening[0]),
                "ask_open": None if opening_conflict else str(opening[1]),
                "bid_close": None if closing_conflict else str(closing[0]),
                "ask_close": None if closing_conflict else str(closing[1]),
                "bid_high": str(high_bid),
                "bid_low": str(low_bid),
                "ask_high": str(high_ask),
                "ask_low": str(low_ask),
                "opening_timestamp_conflict": opening_conflict,
                "closing_timestamp_conflict": closing_conflict,
                "largest_observed_silence_seconds": max(
                    largest_silence,
                    (first - bucket).total_seconds(),
                    (bucket + timedelta(minutes=minutes) - last).total_seconds(),
                ),
            }
        )

    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.execute("PRAGMA query_only=ON")
        for sequence, timestamp, bid_text, ask_text in db.execute(
            "SELECT sequence,timestamp_text,bid_text,ask_text FROM raw_ticks ORDER BY sequence"
        ):
            stamp = datetime.fromisoformat(timestamp)
            current_bucket = datetime.fromtimestamp(
                int(stamp.timestamp()) // seconds_per_bar * seconds_per_bar, UTC
            )
            price = (Decimal(bid_text), Decimal(ask_text))
            if current_bucket != bucket:
                finish()
                bucket = current_bucket
                first = last = stamp
                opening = closing = price
                opening_conflict = closing_conflict = False
                high_bid = low_bid = price[0]
                high_ask = low_ask = price[1]
                count = 0
                start_sequence = sequence
                largest_silence = 0.0
                if len(candles) >= 45000:
                    raise ValueError("Monthly candle limit")
            else:
                assert last is not None
                largest_silence = max(largest_silence, (stamp - last).total_seconds())
                if stamp == first and price != opening:
                    opening_conflict = True
                if stamp == last:
                    closing_conflict |= price != closing
                else:
                    closing = price
                    closing_conflict = False
            high_bid, low_bid = max(high_bid, price[0]), min(low_bid, price[0])
            high_ask, low_ask = max(high_ask, price[1]), min(low_ask, price[1])
            last = stamp
            end_sequence = sequence
            count += 1
        finish()
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != diagnostics["staging_sha256"]:
            raise ValueError("Source changed during aggregation")
    if sum(c["ticks"] for c in candles) != diagnostics["rows"]:
        raise ValueError("Source tick count mismatch")
    return {
        "schema_version": 1,
        "state": "UNVERIFIED_PAIRED_RESEARCH_SUMMARIES",
        "symbol": diagnostics["symbol"],
        "timeframe": f"M{minutes}",
        "source_sha256": diagnostics["source_sha256"],
        "staging_sha256": diagnostics["staging_sha256"],
        "rounding": "NONE",
        "empty_interval_policy": "OMITTED_NO_FILL",
        "ambiguous_edge_policy": "NULL_BOTH_SIDES",
        "availability": "UNVERIFIED",
        "session_schedule": "UNVERIFIED",
        "coverage": "UNVERIFIED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
        "source_ticks": diagnostics["rows"],
        "candle_count": len(candles),
        "ambiguous_edge_candles": sum(
            c["opening_timestamp_conflict"] or c["closing_timestamp_conflict"] for c in candles
        ),
        "candles": candles,
    }


def save(result: dict[str, Any], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(dir=output.parent, delete=False)
    temporary = Path(handle.name)
    try:
        with handle:
            handle.write((json.dumps(result, separators=(",", ":")) + "\n").encode())
            handle.flush()
            os.fsync(handle.fileno())
        os.link(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)


def _locked_file(
    name: str,
    *,
    status: str,
    symbol: str = "",
    timeframe: str = "",
    candle_count: int = 0,
    source_ticks: int = 0,
    gap_count: int = 0,
) -> dict[str, Any]:
    return {
        "name": name,
        "status": status,
        "symbol": symbol,
        "timeframe": timeframe,
        "candle_count": candle_count,
        "source_ticks": source_ticks,
        "gap_count": gap_count,
        "session_schedule": "UNVERIFIED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
    }


def _metadata_prefix(path: Path) -> dict[str, Any] | None:
    raw = path.read_bytes()[:65536]
    marker = b',"candles":'
    index = raw.find(marker)
    if index == -1:
        return None
    try:
        payload = json.loads(raw[:index] + b"}")
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def public_summaries(folder: Path) -> dict[str, Any]:
    locked = {
        "import": "NOT_ATTEMPTED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
        "dispatch": "NOT_ATTEMPTED",
        "session_schedule": "UNVERIFIED",
        "note": (
            "Paired research summaries omit empty intervals and do not certify "
            "sessions, costs, or a backtest."
        ),
    }
    files: list[dict[str, Any]] = []
    if folder.is_dir():
        names = sorted(
            [
                path
                for path in folder.iterdir()
                if path.is_file()
                and (
                    path.name.endswith(".coverage.json")
                    or path.name.endswith("-research.json")
                )
            ]
        )[:20]
        for path in names:
            if path.name.endswith(".coverage.json"):
                raw = path.read_bytes()
                if len(raw) > 256 * 1024:
                    files.append(_locked_file(path.name, status="SUMMARIES_UNUSABLE"))
                    continue
                try:
                    payload = json.loads(raw.decode())
                except (ValueError, UnicodeDecodeError):
                    files.append(_locked_file(path.name, status="SUMMARIES_UNUSABLE"))
                    continue
                gaps = payload.get("interval_gaps")
                if (
                    not isinstance(payload, dict)
                    or not isinstance(payload.get("symbol"), str)
                    or not isinstance(payload.get("candles"), int)
                    or payload["candles"] < 0
                    or not isinstance(gaps, list)
                    or payload.get("session_schedule") != "UNVERIFIED"
                    or payload.get("backtest_eligible") is not False
                    or payload.get("execution_eligible") is not False
                ):
                    files.append(_locked_file(path.name, status="SUMMARIES_UNUSABLE"))
                    continue
                files.append(
                    _locked_file(
                        path.name,
                        status="COVERAGE_UNVERIFIED",
                        symbol=payload["symbol"],
                        timeframe="COVERAGE",
                        candle_count=payload["candles"],
                        source_ticks=int(payload.get("source_ticks_accounted") or 0),
                        gap_count=len(gaps),
                    )
                )
                continue
            if path.stat().st_size > 8 * 1024 * 1024:
                files.append(_locked_file(path.name, status="SUMMARIES_UNUSABLE"))
                continue
            payload = _metadata_prefix(path)
            if (
                payload is None
                or payload.get("state") != "UNVERIFIED_PAIRED_RESEARCH_SUMMARIES"
                or not isinstance(payload.get("symbol"), str)
                or not isinstance(payload.get("timeframe"), str)
                or not isinstance(payload.get("candle_count"), int)
                or payload["candle_count"] < 0
                or payload.get("session_schedule") != "UNVERIFIED"
                or payload.get("coverage") != "UNVERIFIED"
                or payload.get("research_import_eligible") is not False
                or payload.get("backtest_eligible") is not False
                or payload.get("execution_eligible") is not False
                or "candles" in payload
            ):
                files.append(_locked_file(path.name, status="SUMMARIES_UNUSABLE"))
                continue
            files.append(
                _locked_file(
                    path.name,
                    status="UNVERIFIED_PAIRED_RESEARCH_SUMMARIES",
                    symbol=payload["symbol"],
                    timeframe=payload["timeframe"],
                    candle_count=payload["candle_count"],
                    source_ticks=int(payload.get("source_ticks") or 0),
                    gap_count=0,
                )
            )
    if not files:
        status = "NO_STORED_SUMMARIES"
    elif any(item["status"] == "SUMMARIES_UNUSABLE" for item in files):
        status = "SUMMARIES_UNUSABLE"
    else:
        status = "UNVERIFIED_PAIRED_RESEARCH_SUMMARIES"
    return {**locked, "status": status, "file_count": len(files), "files": files}
