"""Inspect vendor holdout-import files. Never returns P&L, trades, or acceptance."""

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
        "actual_fills_verified": False,
        "note": (
            "A vendor holdout-import file is not an accepted holdout, verified fills, "
            "or a measured result. P&L is not returned."
        ),
    }
    payload.update(extra)
    return payload


def _unusable(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "status": "VENDOR_IMPORT_UNUSABLE",
        "evidence_count": 0,
        "actual_fills_verified": False,
        "backtest_eligible": False,
        "execution_eligible": False,
    }


def _fills_verified(payload: dict[str, Any]) -> int | None:
    verified = payload.get("actual_fills_verified")
    if isinstance(verified, int):
        return verified
    evidence = payload.get("evidence")
    if isinstance(evidence, list) and evidence and isinstance(evidence[0], dict):
        result = evidence[0].get("result")
        if isinstance(result, dict):
            nested = result.get("actual_fills_verified")
            if isinstance(nested, int):
                return nested
    return None


def public_imports(folder: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    if folder.is_dir():
        for path in sorted(folder.glob("*holdout-import.json"))[:20]:
            raw = path.read_bytes()
            if len(raw) > 256 * 1024:
                files.append(_unusable(path.name))
                continue
            try:
                payload = json.loads(raw.decode())
            except (ValueError, UnicodeDecodeError):
                files.append(_unusable(path.name))
                continue
            fills = _fills_verified(payload) if isinstance(payload, dict) else None
            evidence = payload.get("evidence") if isinstance(payload, dict) else None
            if (
                not isinstance(payload, dict)
                or not isinstance(payload.get("universe"), str)
                or not isinstance(payload.get("data_as_of"), str)
                or fills != 0
                or payload.get("backtest_eligible") is True
                or payload.get("execution_eligible") is True
                or payload.get("empirical_acceptance") is True
                or not isinstance(evidence, list)
            ):
                files.append(_unusable(path.name))
                continue
            files.append(
                {
                    "name": path.name,
                    "status": "VENDOR_IMPORT_NOT_ACCEPTED",
                    "evidence_count": len(evidence),
                    "actual_fills_verified": False,
                    "backtest_eligible": False,
                    "execution_eligible": False,
                }
            )
    if not files:
        status = "NO_STORED_IMPORT"
    elif any(item["status"] == "VENDOR_IMPORT_UNUSABLE" for item in files):
        status = "VENDOR_IMPORT_UNUSABLE"
    else:
        status = "VENDOR_IMPORT_NOT_ACCEPTED"
    return _locked(status=status, file_count=len(files), files=files)
