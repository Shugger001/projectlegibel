"""Print market-data quality. Never manufactures licensed ticks."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.market_data.quality_report import public_quality  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--folder",
        type=Path,
        default=ROOT / ".local/research/exness-ticks",
    )
    args = parser.parse_args()
    print(json.dumps(public_quality(args.folder), indent=2))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
