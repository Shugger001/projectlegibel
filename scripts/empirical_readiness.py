"""Print the empirical-acceptance checklist. Never claims licensed results."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.research.empirical_readiness import from_evidence_dir  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path)
    args = parser.parse_args()
    try:
        report = from_evidence_dir(args.evidence_dir)
        print(json.dumps(report, indent=2))
        return 2
    except Exception as exc:
        print(
            f"Empirical readiness unavailable ({type(exc).__name__}); acceptance remains blocked.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
