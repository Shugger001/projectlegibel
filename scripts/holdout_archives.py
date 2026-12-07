"""Report whether required November holdout tick ZIP files are present."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.market_data.holdout_archives import inspect_protocol_file  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--protocol",
        type=Path,
        default=ROOT / "configs/research/november-15-20-2026-holdout-archives.json",
    )
    parser.add_argument(
        "--folder",
        type=Path,
        default=ROOT / ".local/research/exness-ticks",
    )
    args = parser.parse_args()
    try:
        report = inspect_protocol_file(args.folder, args.protocol)
        print(json.dumps(report, indent=2))
        if report["completeness"] == "COMPLETE_FILES":
            return 0
        return 2
    except Exception as exc:
        print(
            f"Holdout archive inspection failed ({type(exc).__name__}); completeness unclaimed.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
