"""Probe wired research libraries. Never places orders or unlocks live trading."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.research.external_stack import probe_all  # noqa: E402


def main() -> int:
    try:
        print(json.dumps(probe_all(), indent=2, default=str))
        return 2
    except Exception as exc:
        print(
            f"Research stack unavailable ({type(exc).__name__}); no order was sent.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
