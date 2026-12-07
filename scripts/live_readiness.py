"""Print the Phase 11 live-readiness report. Live trading stays locked."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.research.live_readiness import assess  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path)
    parser.add_argument(
        "--holdout-protocol",
        type=Path,
        default=ROOT / "configs/research/november-15-20-2026-holdout-archives.json",
    )
    parser.add_argument(
        "--holdout-folder",
        type=Path,
        default=ROOT / ".local/research/exness-ticks",
    )
    args = parser.parse_args()
    try:
        report = assess(
            evidence_dir=args.evidence_dir,
            holdout_folder=args.holdout_folder,
            holdout_protocol=args.holdout_protocol,
            emergency_stop_engaged=None,
        )
        print(json.dumps(report, indent=2))
        return 2
    except Exception as exc:
        print(
            f"Live-readiness unavailable ({type(exc).__name__}); live trading remains locked.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
