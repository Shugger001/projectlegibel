"""Print a journal-backed observation session. Never invents telemetry."""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.mt5_bridge.observation_session import inspect  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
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
    args = parser.parse_args()
    report = inspect(
        now=datetime.now(UTC),
        telemetry_journal=args.telemetry_journal,
        inventory_journal=args.inventory_journal,
    )
    print(json.dumps(report, indent=2))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
