"""Combine authenticated overlapping history windows without weakening wire limits."""

import hashlib
import hmac
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

from services.mt5_bridge.inventory import (
    DealEvidence,
    Inventory,
    InventoryReport,
    OrderEvidence,
    PositionEvidence,
    signature,
)
from services.mt5_bridge.transport import Pairing


class CoverageError(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class CombinedInventory:
    window_start: datetime
    window_end: datetime
    captured_at: datetime
    active_orders: tuple[OrderEvidence, ...]
    history_orders: tuple[OrderEvidence, ...]
    deals: tuple[DealEvidence, ...]
    positions: tuple[PositionEvidence, ...]


def combine(baseline_at: datetime, latest: Inventory, older: list[Inventory]) -> CombinedInventory:
    if latest.window_end - baseline_at > timedelta(days=30) or len(older) > 10000:
        raise CoverageError("HISTORY_ARCHIVE_LIMIT")
    identity = (latest.login, latest.server, latest.company)
    if any((s.login, s.server, s.company) != identity for s in older):
        raise CoverageError("HISTORY_ARCHIVE_IDENTITY_MISMATCH")
    if any(s.window_end > latest.window_end for s in older):
        raise CoverageError("HISTORY_CLOCK_ORDER_REQUIRES_REVIEW")
    windows = sorted(
        [s for s in older if s.window_end > baseline_at] + [latest],
        key=lambda s: (s.window_end, s.captured_at),
    )
    cursor = baseline_at
    for snapshot in sorted(windows, key=lambda s: (s.window_start, s.window_end)):
        if snapshot.window_start > cursor:
            raise CoverageError("COVERAGE_GAP")
        cursor = max(cursor, snapshot.window_end)
    if cursor < latest.window_end:
        raise CoverageError("COVERAGE_GAP")
    orders: dict[int, OrderEvidence] = {}
    deals: dict[int, DealEvidence] = {}
    prior_windows: list[Inventory] = []
    for snapshot in windows:
        present = {d.ticket for d in snapshot.deals}
        if any(
            snapshot.window_start <= d.occurred_at <= snapshot.window_end
            and d.ticket not in present
            for d in deals.values()
        ):
            raise CoverageError("HISTORY_RECORD_DISAPPEARED")
        for order in snapshot.history_orders:
            if order.ticket in orders and orders[order.ticket] != order:
                raise CoverageError("HISTORY_REVISION_REQUIRES_REVIEW")
            orders[order.ticket] = order
        for deal in snapshot.deals:
            if deal.ticket not in deals and any(
                prior.window_start <= deal.occurred_at <= prior.window_end
                for prior in prior_windows
            ):
                raise CoverageError("HISTORY_LATE_RECORD_REQUIRES_REVIEW")
            if deal.ticket in deals and deals[deal.ticket] != deal:
                raise CoverageError("HISTORY_REVISION_REQUIRES_REVIEW")
            deals[deal.ticket] = deal
        if len(orders) > 10000 or len(deals) > 10000:
            raise CoverageError("HISTORY_ARCHIVE_LIMIT")
        prior_windows.append(snapshot)
        cursor = max(cursor, snapshot.window_end)
    if cursor < latest.window_end:
        raise CoverageError("COVERAGE_GAP")
    return CombinedInventory(
        window_start=baseline_at,
        window_end=latest.window_end,
        captured_at=latest.captured_at,
        active_orders=latest.active_orders,
        history_orders=tuple(sorted(orders.values(), key=lambda o: o.ticket)),
        deals=tuple(sorted(deals.values(), key=lambda d: (d.occurred_at, d.ticket))),
        positions=latest.positions,
    )


_CACHE: dict[str, tuple[tuple[Any, ...], CombinedInventory, dict[str, Any]]] = {}


def resolve(
    folder: Path, pairing: Pairing, baseline_id: UUID, baseline_at: datetime, latest: Inventory
) -> tuple[CombinedInventory, dict[str, Any]]:
    # Local import avoids a dependency cycle: the log recorder also evaluates
    # comparisons. Verification reads records only and never records recursively.
    from services.mt5_bridge.review_log import MAX_BYTES, checked_rows

    path = folder / "reviews.sqlite"
    if not path.is_file() or path.stat().st_size > MAX_BYTES + 8 * 1024 * 1024:
        raise CoverageError("HISTORY_ARCHIVE_UNAVAILABLE")
    stamp = path.stat()
    fingerprint = (
        stamp.st_mtime_ns,
        stamp.st_size,
        str(baseline_id),
        baseline_at,
        hashlib.sha256(latest.model_dump_json().encode()).hexdigest(),
        hashlib.sha256(pairing.secret.get_secret_value().encode()).hexdigest(),
        pairing.bridge_id,
    )
    cache = _CACHE.get(str(path))
    if cache is not None and cache[0] == fingerprint:
        return cache[1], dict(cache[2])
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2) as db:
            db.execute("BEGIN")
            rows = checked_rows(db, pairing)
        seen: dict[UUID, InventoryReport] = {}
        for row in rows:
            body = json.loads(row[3])
            if body["baseline_archive"]["baseline"]["baseline_id"] != str(baseline_id):
                continue
            report = InventoryReport.model_validate(body["inventory"])
            if (
                not hmac.compare_digest(report.signature, signature(report, pairing))
                or report.bridge_id != pairing.bridge_id
            ):
                raise ValueError("Archived source authentication failed")
            if report.message_id in seen and seen[report.message_id] != report:
                raise ValueError("Archived source identity conflict")
            seen[report.message_id] = report
        combined = combine(baseline_at, latest, [r.payload for r in seen.values()])
        details = {
            "state": "CONTIGUOUS_ARCHIVE"
            if latest.window_start > baseline_at
            else "CURRENT_WINDOW_AND_ARCHIVE",
            "from": baseline_at.isoformat(),
            "through": latest.window_end.isoformat(),
            "archived_windows": len(seen),
            "archive_head": rows[-1][4] if rows else "0" * 64,
        }
        if len(_CACHE) >= 8:
            _CACHE.clear()
        _CACHE[str(path)] = (fingerprint, combined, details)
        return combined, dict(details)
    except CoverageError:
        raise
    except Exception:
        raise CoverageError("HISTORY_ARCHIVE_UNAVAILABLE") from None
