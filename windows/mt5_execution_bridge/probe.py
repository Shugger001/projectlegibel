"""Explicit Windows-only demo observation. No credentials, transport or order submission."""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from windows.mt5_execution_bridge.reader import (  # noqa: E402
    ProbeProfile,
    StaleBrokerQuote,
    load_terminal,
    observe,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument(
        "--output", type=Path, required=True, help="Private local observation file; must not exist"
    )
    args = parser.parse_args()
    try:
        api = load_terminal()  # Reject macOS/unsupported ABI before loading the optional package.
        with args.profile.open("rb") as handle:
            raw = handle.read(128 * 1024 + 1)
        if len(raw) > 128 * 1024:
            raise ValueError("Profile size limit")
        profile = ProbeProfile.model_validate_json(raw)
        if not Path(profile.terminal_path).is_file():
            raise ValueError("Configured terminal executable missing")
        result = observe(api, profile)
        encoded = result.model_dump_json().encode()
        args.output.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
        print(
            json.dumps(
                {
                    "status": "READ_ONLY_DEMO_OBSERVATION",
                    "output": str(args.output),
                    "execution_eligible": False,
                    "reconciliation": "UNVERIFIED",
                }
            )
        )
        return 0
    except StaleBrokerQuote:
        print(
            json.dumps(
                {
                    "status": "STALE_BROKER_QUOTES",
                    "observation_saved": False,
                    "execution_eligible": False,
                    "reconciliation": "UNVERIFIED",
                    "next_step": "Retry when fresh broker quotes are available. "
                    "Market closure is one possible cause; freshness checks remain enabled.",
                }
            ),
            file=sys.stderr,
        )
        return 2
    except Exception as exc:
        print(
            f"MT5 read-only probe unavailable ({type(exc).__name__}); no connection, fill or reconciliation success claimed.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
