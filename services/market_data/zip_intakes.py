"""Inspect ZIP intake sidecars. Never restages archives or records rights."""

import json
from pathlib import Path
from typing import Any


def _locked(**extra: object) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "import": "NOT_ATTEMPTED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
        "dispatch": "NOT_ATTEMPTED",
        "note": (
            "A ZIP intake sidecar is not licensed rights, session completeness, or a backtest. "
            "Archives are not restaged."
        ),
    }
    payload.update(extra)
    return payload


def _unusable(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "status": "INTAKE_UNUSABLE",
        "archive": "",
        "rows": 0,
        "rights_attestation": "UNUSABLE",
        "availability_basis": "UNUSABLE",
        "backtest_eligible": False,
        "execution_eligible": False,
    }


def public_intakes(folder: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    if folder.is_dir():
        for path in sorted(folder.glob("*.intake.json"))[:20]:
            raw = path.read_bytes()
            if len(raw) > 64 * 1024:
                files.append(_unusable(path.name))
                continue
            try:
                payload = json.loads(raw.decode())
            except (ValueError, UnicodeDecodeError):
                files.append(_unusable(path.name))
                continue
            if (
                not isinstance(payload, dict)
                or not isinstance(payload.get("file"), str)
                or not isinstance(payload.get("rows"), int)
                or payload["rows"] < 0
                or payload.get("research_import_eligible") is not False
                or payload.get("backtest_eligible") is not False
                or payload.get("execution_eligible") is not False
                or payload.get("rights_attestation") != "NOT_YET_RECORDED_FOR_THIS_SOURCE"
                or payload.get("availability_basis") != "DOWNLOAD_TIME_NOT_CONFIRMED"
            ):
                files.append(_unusable(path.name))
                continue
            files.append(
                {
                    "name": path.name,
                    "status": "INTAKE_RIGHTS_NOT_RECORDED",
                    "archive": payload["file"],
                    "rows": payload["rows"],
                    "rights_attestation": payload["rights_attestation"],
                    "availability_basis": payload["availability_basis"],
                    "backtest_eligible": False,
                    "execution_eligible": False,
                }
            )
    if not files:
        status = "NO_STORED_INTAKE"
    elif any(item["status"] == "INTAKE_UNUSABLE" for item in files):
        status = "INTAKE_UNUSABLE"
    else:
        status = "INTAKE_RIGHTS_NOT_RECORDED"
    return _locked(status=status, file_count=len(files), files=files)
