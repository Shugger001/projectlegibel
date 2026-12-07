"""Read the standalone demo runner journal. Never treats it as broker quote evidence."""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from services.market_data.schemas import StrictModel
from services.risk_engine.schemas import Positive


class JournalSubmission(StrictModel):
    order_id: int
    deal_id: int
    position_id: int | None = None
    symbol: str
    type_code: int
    intended_price: Positive
    volume: Positive


class DemoJournal(StrictModel):
    position_ids: tuple[int, ...]
    submissions: tuple[JournalSubmission, ...]
    completed: bool
    execute: bool | None = None
    server: str | None = None
    symbol: str | None = None


def read_journal(path: Path, *, max_bytes: int = 256 * 1024) -> DemoJournal:
    raw = path.read_bytes()
    if len(raw) > max_bytes:
        raise ValueError("Journal exceeds size limit")
    rows = [json.loads(line) for line in raw.decode().splitlines() if line.strip()]
    if len(rows) > 200:
        raise ValueError("Journal event limit")
    submissions: dict[int, dict[str, Any]] = {}
    pending: dict[str, dict[str, Any]] = {}
    positions: list[int] = []
    completed = False
    execute = None
    server = None
    symbol = None
    for row in rows:
        name = row.get("event")
        if name == "preflight":
            execute = bool(row.get("execute"))
            server = row.get("server")
            symbol = row.get("symbol")
        elif name == "submission_started":
            request = row["request"]
            pending[row["leg"]] = {
                "symbol": request["symbol"],
                "type_code": int(request["type"]),
                "intended_price": Decimal(str(request["price"])),
                "volume": Decimal(str(request["volume"])),
            }
        elif name == "submission_returned":
            started = pending.pop(row["leg"])
            submissions[int(row["deal_id"])] = {
                "symbol": started["symbol"],
                "type_code": started["type_code"],
                "intended_price": started["intended_price"],
                "volume": started["volume"],
                "order_id": int(row["order_id"]),
                "deal_id": int(row["deal_id"]),
            }
        elif name in ("opening_fill", "closing_fill"):
            deal_id = int(row["deal_id"])
            if deal_id in submissions:
                submissions[deal_id]["position_id"] = int(row["position_id"])
            if int(row["position_id"]) not in positions:
                positions.append(int(row["position_id"]))
        elif name == "completed":
            completed = True
            if int(row["position_id"]) not in positions:
                positions.append(int(row["position_id"]))
    records = []
    for item in submissions.values():
        if item.get("position_id") is None:
            raise ValueError("Journal submission lacks a matching fill identity")
        records.append(JournalSubmission.model_validate(item))
    return DemoJournal(
        position_ids=tuple(positions),
        submissions=tuple(records),
        completed=completed,
        execute=execute,
        server=server if isinstance(server, str) else None,
        symbol=symbol if isinstance(symbol, str) else None,
    )


def intended_prices(journal: DemoJournal) -> dict[int, Decimal]:
    return {item.deal_id: item.intended_price for item in journal.submissions}
