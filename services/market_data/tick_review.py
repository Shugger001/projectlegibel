"""Read-only diagnostics of staged source ticks; never normalization or acceptance."""

import hashlib
import json
import sqlite3
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any


def review(path: Path) -> dict[str, Any]:
    if path.stat().st_size > 1_000_000_000:
        raise ValueError("Staging size limit")
    with path.open("rb") as source:
        before = hashlib.file_digest(source, "sha256").hexdigest()
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.execute("PRAGMA query_only=ON")
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("Staging integrity failed")
        metadata = json.loads(
            db.execute("SELECT value FROM metadata WHERE key='report'").fetchone()[0]
        )
        count = same_price = different_price = multi_groups = duplicate_groups = 0
        previous_time = None
        previous_price = None
        group_first_price = None
        group_count = 0
        group_conflicting = False
        gaps: list[dict[str, Any]] = []
        daily: dict[str, dict[str, Any]] = {}
        histogram: dict[str, int] = {}
        max_places = 0
        over_ten = 0
        for sequence, timestamp, bid_text, ask_text in db.execute(
            "SELECT sequence,timestamp_text,bid_text,ask_text FROM raw_ticks ORDER BY sequence"
        ):
            count += 1
            if sequence != count or count > 3_000_000:
                raise ValueError("Source sequence mismatch or row limit")
            stamp = datetime.fromisoformat(timestamp)
            offset = stamp.utcoffset()
            if offset is None or offset.total_seconds() != 0:
                raise ValueError("Non-UTC source timestamp")
            if (stamp.year, stamp.month) != (metadata["year"], metadata["month"]):
                raise ValueError("Unexpected source month")
            bid, ask = Decimal(bid_text), Decimal(ask_text)
            if not bid.is_finite() or not ask.is_finite() or not 0 < bid <= ask:
                raise ValueError("Invalid source prices")
            price = (bid, ask)
            for value in price:
                places = max(0, -int(value.as_tuple().exponent))
                max_places = max(max_places, places)
                histogram[str(places)] = histogram.get(str(places), 0) + 1
                over_ten += places > 10
            if previous_time is not None:
                seconds = (stamp - previous_time).total_seconds()
                if seconds < 0:
                    raise ValueError("Backward timestamp")
                if seconds == 0:
                    group_count += 1
                    same_price += price == previous_price
                    different_price += price != previous_price
                    group_conflicting |= price != group_first_price
                else:
                    if group_count > 1:
                        duplicate_groups += 1
                        multi_groups += group_conflicting
                    group_count = 1
                    group_first_price = price
                    group_conflicting = False
                if seconds > 60:
                    gaps.append(
                        {
                            "after": previous_time.isoformat(),
                            "next": stamp.isoformat(),
                            "seconds": seconds,
                        }
                    )
                    # Retain only the twenty longest gaps, while daily counts remain bounded.
                    gaps.sort(key=lambda item: item["seconds"], reverse=True)
                    del gaps[20:]
            else:
                group_count = 1
                group_first_price = price
            day = stamp.date().isoformat()
            if len(daily) > 31:
                raise ValueError("Unexpected month coverage")
            if day not in daily:
                daily[day] = {"rows": 0, "first": timestamp, "last": timestamp}
            daily[day]["rows"] += 1
            daily[day]["last"] = timestamp
            previous_time, previous_price = stamp, price
        if group_count > 1:
            duplicate_groups += 1
            multi_groups += group_conflicting
        if count != metadata["rows"] or not count:
            raise ValueError("Stored row count mismatch")
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != before:
            raise ValueError("Staging changed during review")
    return {
        "state": "DIAGNOSTICS_ONLY_REVIEW_REQUIRED",
        "staging_sha256": before,
        "source_sha256": metadata["source_sha256"],
        "symbol": metadata["symbol"],
        "rows": count,
        "adjacent_same_timestamp_same_price": same_price,
        "adjacent_same_timestamp_changed_price": different_price,
        "duplicate_timestamp_groups": duplicate_groups,
        "conflicting_timestamp_groups": multi_groups,
        "decimal_places_histogram": histogram,
        "maximum_decimal_places": max_places,
        "prices_over_10_decimal_places": over_ten,
        "daily_coverage": daily,
        "longest_gaps": gaps,
        "duplicate_resolution": "NONE_SOURCE_ORDER_PRESERVED",
        "rounding": "NONE",
        "session_schedule": "UNVERIFIED",
        "availability": "UNVERIFIED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
        "limitations": [
            "Equal timestamps do not prove intra-timestamp market order.",
            "Decimal tails do not establish permitted rounding or historical precision.",
            "Observed gaps do not establish trading sessions or feed completeness.",
            "Stored source hash is provenance metadata, not independent authentication.",
        ],
    }


def public_diagnostics(folder: Path) -> dict[str, Any]:
    locked = {
        "import": "NOT_ATTEMPTED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
        "dispatch": "NOT_ATTEMPTED",
        "session_schedule": "UNVERIFIED",
        "note": "Stored tick diagnostics are not licensed rights, session coverage, or a backtest.",
    }
    files: list[dict[str, Any]] = []
    if folder.is_dir():
        paths = sorted(folder.glob("*.raw.diagnostics.json"))[:20]
        for path in paths:
            raw = path.read_bytes()
            if len(raw) > 256 * 1024:
                files.append(_unusable(path.name))
                continue
            try:
                payload = json.loads(raw.decode())
            except (ValueError, UnicodeDecodeError):
                files.append(_unusable(path.name))
                continue
            if (
                not isinstance(payload, dict)
                or payload.get("state") != "DIAGNOSTICS_ONLY_REVIEW_REQUIRED"
                or not isinstance(payload.get("symbol"), str)
                or not isinstance(payload.get("rows"), int)
                or payload["rows"] < 0
                or not isinstance(payload.get("conflicting_timestamp_groups"), int)
                or payload["conflicting_timestamp_groups"] < 0
                or payload.get("session_schedule") != "UNVERIFIED"
                or payload.get("research_import_eligible") is not False
                or payload.get("backtest_eligible") is not False
                or payload.get("execution_eligible") is not False
            ):
                files.append(_unusable(path.name))
                continue
            files.append(
                {
                    "name": path.name,
                    "status": "DIAGNOSTICS_ONLY_REVIEW_REQUIRED",
                    "symbol": payload["symbol"],
                    "rows": payload["rows"],
                    "conflicting_timestamp_groups": payload["conflicting_timestamp_groups"],
                    "session_schedule": "UNVERIFIED",
                    "research_import_eligible": False,
                    "backtest_eligible": False,
                    "execution_eligible": False,
                }
            )
    if not files:
        status = "NO_STORED_DIAGNOSTICS"
    elif all(item["status"] == "DIAGNOSTICS_ONLY_REVIEW_REQUIRED" for item in files):
        status = "DIAGNOSTICS_ONLY_REVIEW_REQUIRED"
    else:
        status = "DIAGNOSTICS_UNUSABLE"
    return {**locked, "status": status, "file_count": len(files), "files": files}


def _unusable(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "status": "DIAGNOSTICS_UNUSABLE",
        "symbol": "",
        "rows": 0,
        "conflicting_timestamp_groups": 0,
        "session_schedule": "UNVERIFIED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
    }
