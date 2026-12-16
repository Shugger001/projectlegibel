"""Read-only Windows observation preflight. Never starts send.py or prints secrets."""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import sys
import sysconfig
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from services.mt5_bridge.transport import Pairing
from windows.mt5_execution_bridge.reader import ProbeProfile


def _file_state(path: Path) -> str:
    if not path.is_file():
        return "MISSING"
    if path.stat().st_size <= 0:
        return "EMPTY"
    return "PRESENT"


def inspect(*, pairing: Path, profile: Path) -> dict[str, Any]:
    host = sys.platform
    abi = sysconfig.get_platform()
    in_venv = sys.prefix != sys.base_prefix
    mt5 = importlib.util.find_spec("MetaTrader5") is not None
    pairing_state = _file_state(pairing)
    profile_state = _file_state(profile)
    pairing_parse = "NOT_ATTEMPTED"
    profile_parse = "NOT_ATTEMPTED"
    if pairing_state == "PRESENT":
        try:
            Pairing.model_validate_json(pairing.read_bytes())
            pairing_parse = "VALID"
        except (OSError, ValidationError, UnicodeDecodeError, ValueError):
            pairing_parse = "INVALID"
    if profile_state == "PRESENT":
        try:
            ProbeProfile.model_validate_json(profile.read_bytes())
            profile_parse = "VALID"
        except (OSError, ValidationError, UnicodeDecodeError, ValueError):
            profile_parse = "INVALID"
    terminal_path = "NOT_READ"
    if profile_parse == "VALID":
        loaded = ProbeProfile.model_validate_json(profile.read_bytes())
        path = Path(loaded.terminal_path)
        terminal_path = "PRESENT" if path.is_file() else "MISSING_ON_THIS_HOST"
    return {
        "status": "PREFLIGHT_ONLY",
        "sender_started": False,
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
        "dispatch": "NOT_ATTEMPTED",
        "checks": {
            "host": host,
            "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "abi": abi,
            "virtual_environment": "YES" if in_venv else "NO",
            "windows_x64": "YES" if host == "win32" and abi == "win-amd64" else "NO",
            "metatrader5_package": "PRESENT" if mt5 else "ABSENT",
            "tailscale_cli": "PRESENT" if shutil.which("tailscale") else "MISSING",
            "pairing_file": pairing_state,
            "pairing_parse": pairing_parse,
            "profile_file": profile_state,
            "profile_parse": profile_parse,
            "terminal_executable": terminal_path,
            "sender": "NOT_STARTED_BY_PREFLIGHT",
        },
        "note": "Preflight does not start the sender, initialize trading, or print secrets.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairing", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    args = parser.parse_args()
    report = inspect(pairing=args.pairing, profile=args.profile)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
