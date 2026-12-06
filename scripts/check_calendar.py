"""Assess a permitted manually supplied calendar snapshot. No import or order mutation."""

import argparse
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.news.evaluation import assess_news  # noqa: E402
from services.news.providers import ManualCalendarProvider  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--quote", required=True)
    parser.add_argument("--at", type=datetime.fromisoformat, required=True)
    args = parser.parse_args()
    try:
        assessment = assess_news(
            ManualCalendarProvider(args.snapshot, expected_sha256=args.sha256),
            base_currency=args.base,
            quote_currency=args.quote,
            now=args.at,
        )
        print(assessment.model_dump_json(indent=2))
        return 2 if assessment.restricted else 0
    except Exception as exc:
        print(
            f"Calendar assessment unavailable ({type(exc).__name__}); entries remain blocked.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
