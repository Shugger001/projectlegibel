"""Record a five-question research grill. Never places orders or unlocks live trading."""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.research.socratic_gate import grade, inspect, questions, record  # noqa: E402

STORE = ROOT / ".local/research/socratic-reviews"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["questions", "grade", "record", "inspect"])
    parser.add_argument("--command-id", type=UUID)
    parser.add_argument("--answers", type=Path)
    parser.add_argument("--store", type=Path, default=STORE)
    args = parser.parse_args()
    try:
        if args.action == "questions":
            print(json.dumps(questions(), indent=2))
            return 2
        answers = json.loads(args.answers.read_bytes()) if args.answers else {}
        if not isinstance(answers, dict):
            raise ValueError("Answers must be a JSON object")
        if args.action == "grade":
            print(json.dumps(grade(answers), indent=2))
            return 2
        if args.command_id is None:
            raise ValueError("command-id is required")
        now = datetime.now(UTC)
        if args.action == "inspect":
            print(json.dumps(inspect(args.store, args.command_id), indent=2))
            return 2
        print(json.dumps(record(args.store, args.command_id, answers, now=now), indent=2))
        return 2
    except Exception as exc:
        print(
            f"Socratic gate unavailable ({type(exc).__name__}); no order was sent.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
