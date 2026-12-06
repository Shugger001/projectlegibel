"""Bounded, lossless Exness tick staging. Never an accepted market dataset."""

import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import tempfile
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

HEADER = ["Exness", "Symbol", "Timestamp", "Bid", "Ask"]
STAMP = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{1,6}Z")
PRICE = re.compile(r"\d+(?:\.\d+)?")


def stage(source: Path, output: Path, *, symbol: str, year: int, month: int) -> dict[str, object]:
    """Store exact row fields and sequence; publish exclusively after full validation."""
    if not re.fullmatch(r"[A-Z]{6}", symbol) or not 2000 <= year <= 2100 or not 1 <= month <= 12:
        raise ValueError("Invalid explicit source scope")
    if source.stat().st_size > 100_000_000 or output.exists():
        raise ValueError("Input too large or output already exists")
    with source.open("rb") as initial:
        digest = hashlib.file_digest(initial, "sha256").hexdigest()
    output.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(dir=output.parent, suffix=".staging", delete=False)
    temporary = Path(handle.name)
    handle.close()
    connection = sqlite3.connect(temporary)
    report: dict[str, object] = {
        "schema_version": 1,
        "state": "RAW_STAGED_REVIEW_REQUIRED",
        "source_sha256": digest,
        "symbol": symbol,
        "year": year,
        "month": month,
        "timestamp_basis": "SOURCE_EXPLICIT_Z_UTC",
        "availability_basis": "UNVERIFIED",
        "rights": "UNVERIFIED_FOR_THIS_SOURCE",
        "session_schedule": "UNVERIFIED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
        "normalization": "NONE",
        "duplicate_policy": "PRESERVE_SOURCE_SEQUENCE",
    }
    try:
        connection.execute(
            "CREATE TABLE raw_ticks(sequence INTEGER PRIMARY KEY, source TEXT NOT NULL, symbol TEXT NOT NULL, timestamp_text TEXT NOT NULL, bid_text TEXT NOT NULL, ask_text TEXT NOT NULL)"
        )
        connection.execute("CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        count = duplicates = precision = gaps = 0
        max_gap = 0.0
        previous = None
        with ZipFile(source) as archive:
            entries = archive.infolist()
            if (
                len(entries) != 1
                or entries[0].file_size > 200_000_000
                or entries[0].filename != f"Exness_{symbol}_{year}_{month:02d}.csv"
            ):
                raise ValueError("Unexpected archive layout or expansion size")
            with archive.open(entries[0]) as raw:
                reader = csv.reader(
                    io.TextIOWrapper(raw, encoding="utf-8", newline=""), strict=True
                )
                if next(reader, None) != HEADER:
                    raise ValueError("Unexpected CSV header")
                for count, row in enumerate(reader, 1):
                    if count > 3_000_000 or len(row) != 5 or any(len(v) > 100 for v in row):
                        raise ValueError("Row contract or count limit")
                    provider, instrument, timestamp, bid_text, ask_text = row
                    if (
                        provider != "exness"
                        or instrument != symbol
                        or not STAMP.fullmatch(timestamp)
                    ):
                        raise ValueError("Source identity or UTC timestamp mismatch")
                    stamp = datetime.fromisoformat(timestamp)
                    if (stamp.year, stamp.month) != (year, month):
                        raise ValueError("Row outside declared source month")
                    if not PRICE.fullmatch(bid_text) or not PRICE.fullmatch(ask_text):
                        raise ValueError("Invalid exact decimal source price")
                    bid, ask = Decimal(bid_text), Decimal(ask_text)
                    if not 0 < bid <= ask:
                        raise ValueError("Invalid or crossed source prices")
                    precision += sum(int(v.as_tuple().exponent) < -10 for v in (bid, ask))
                    if previous is not None:
                        gap = (stamp - previous).total_seconds()
                        if gap < 0:
                            raise ValueError("Backward source timestamp")
                        duplicates += gap == 0
                        gaps += gap > 60
                        max_gap = max(max_gap, gap)
                    else:
                        report["first_timestamp"] = timestamp
                    previous = stamp
                    report["last_timestamp"] = timestamp
                    connection.execute("INSERT INTO raw_ticks VALUES(?,?,?,?,?,?)", (count, *row))
        if not count:
            raise ValueError("Empty source history")
        # Recheck source identity before publishing: no changed ZIP can inherit the prior hash.
        with source.open("rb") as original:
            if hashlib.file_digest(original, "sha256").hexdigest() != digest:
                raise ValueError("Source changed during staging")
        report.update(
            rows=count,
            duplicate_timestamps=duplicates,
            prices_over_10_decimal_places=precision,
            gaps_over_60_seconds=gaps,
            max_gap_seconds=max_gap,
        )
        connection.execute(
            "INSERT INTO metadata VALUES(?,?)", ("report", json.dumps(report, sort_keys=True))
        )
        connection.commit()
        if connection.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("Staging integrity failed")
        connection.close()
        os.chmod(temporary, 0o600)
        with temporary.open("rb") as saved:
            os.fsync(saved.fileno())
        os.link(temporary, output)
        return report
    finally:
        connection.close()
        temporary.unlink(missing_ok=True)
