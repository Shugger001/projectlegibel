"""Review a strategy candidate against broker, calendar, quality and lineage files.

Never places orders or unlocks live trading.
"""

import argparse
import json
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.demo_integration.journal import read_journal  # noqa: E402
from services.demo_integration.producers import observe_broker  # noqa: E402
from services.demo_integration.quality import QuoteSample  # noqa: E402
from services.demo_integration.round_trip import DemoExport  # noqa: E402
from services.demo_integration.workflow import evaluate  # noqa: E402
from services.mt5_bridge.inventory import Inventory  # noqa: E402
from services.trading_engine.schemas import StrategyDecision  # noqa: E402


def load_json(path: Path, limit: int) -> bytes:
    raw = path.read_bytes()
    if len(raw) > limit:
        raise ValueError(f"{path} exceeds size limit")
    return raw


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--export", type=Path)
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--quotes", type=Path)
    parser.add_argument("--journal", type=Path)
    parser.add_argument("--journal-position-id", type=int, action="append", default=[])
    parser.add_argument("--tick-size", type=Decimal)
    parser.add_argument("--runtime-mode", default="LIVE_LOCKED")
    parser.add_argument("--inventory-journal", type=Path)
    args = parser.parse_args()
    try:
        candidate = StrategyDecision.model_validate_json(load_json(args.candidate, 128 * 1024))
        export = (
            DemoExport.model_validate_json(load_json(args.export, 2 * 1024 * 1024))
            if args.export
            else None
        )
        inventory = (
            Inventory.model_validate_json(load_json(args.inventory, 2 * 1024 * 1024))
            if args.inventory
            else None
        )
        quotes: tuple[QuoteSample, ...] = ()
        if args.quotes:
            payload = json.loads(load_json(args.quotes, 512 * 1024))
            quotes = tuple(QuoteSample.model_validate(item) for item in payload)
        journal = read_journal(args.journal) if args.journal else None
        now = datetime.now(UTC)
        report = evaluate(
            candidate=candidate,
            risk=None,
            export=export,
            inventory=inventory,
            quotes=quotes,
            journal=journal,
            journal_position_ids=tuple(args.journal_position_id),
            tick_size=args.tick_size,
            now=now,
            runtime_mode=args.runtime_mode,
            broker=observe_broker(
                now=now,
                inventory_journal=args.inventory_journal,
                inventory=inventory,
            ),
        )
        print(json.dumps(report, indent=2))
        return 2
    except Exception as exc:
        print(
            f"Integrated demo review unavailable ({type(exc).__name__}); no execution claimed.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
