"""Match one MT5 demo position to its opening and closing broker orders."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.demo_integration.round_trip import DemoExport, verify  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("--position-id", required=True, type=int)
    args = parser.parse_args()
    if args.position_id <= 0:
        parser.error("Position ID must be positive")
    try:
        result = verify(DemoExport.model_validate_json(args.export.read_bytes()), args.position_id)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Verification failed: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
