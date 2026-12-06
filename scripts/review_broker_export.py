"""Inspect an authenticated raw broker export without importing research data."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services.mt5_bridge.research_exports import inspect_export  # noqa: E402
from services.mt5_bridge.transport import Pairing  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--pairing", type=Path, default=ROOT / ".local/bridge/pairing.json")
    args = parser.parse_args()
    try:
        pairing = Pairing.model_validate_json(args.pairing.read_bytes())
        print(json.dumps(inspect_export(args.zip, pairing)))
        return 0
    except Exception:
        print(
            "Historical export review unavailable; no data, rights or backtest acceptance claimed."
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
