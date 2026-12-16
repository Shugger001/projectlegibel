"""Print read-only observation preflight. Never starts a sender."""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.mt5_bridge.observation_preflight import inspect  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairing", type=Path, default=ROOT / ".local/bridge/pairing.json")
    parser.add_argument(
        "--telemetry-journal",
        type=Path,
        default=ROOT / ".local/bridge/telemetry.sqlite",
    )
    parser.add_argument(
        "--inventory-journal",
        type=Path,
        default=ROOT / ".local/bridge/inventory.sqlite",
    )
    parser.add_argument("--profile", type=Path)
    args = parser.parse_args()
    report = inspect(
        now=datetime.now(UTC),
        pairing=args.pairing,
        telemetry_journal=args.telemetry_journal,
        inventory_journal=args.inventory_journal,
        profile=args.profile,
    )
    print(json.dumps(report, indent=2))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
