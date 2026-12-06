"""Stage a private Exness ZIP losslessly; never import approved market data."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services.market_data.exness_ticks import stage  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--month", type=int, required=True)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                stage(args.zip, args.output, symbol=args.symbol, year=args.year, month=args.month)
            )
        )
        return 0
    except Exception:
        print(
            "Raw staging failed; no accepted dataset or backtest approval was created.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
