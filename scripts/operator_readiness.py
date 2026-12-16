"""Print operator readiness labels. Never invents percentages or live unlock."""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.research.operator_readiness import assess  # noqa: E402


def main() -> int:
    report = assess(now=datetime.now(UTC), root=ROOT)
    print(json.dumps(report, indent=2, default=str))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
