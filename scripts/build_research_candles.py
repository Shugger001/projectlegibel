"""Build exact, explicitly unapproved paired research summaries from staged ticks."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services.market_data.research_candles import build, save  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--minutes", type=int, choices=(1, 5, 15), default=15)
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Existing output")
        result = build(args.staging, minutes=args.minutes)
        save(result, args.output)
        print(json.dumps({k: v for k, v in result.items() if k != "candles"}))
        return 0
    except Exception:
        print(
            "Research aggregation failed; no accepted dataset or trading approval created.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
