"""Check required daily tick ZIP presence and hashes. Never stages, imports, or accepts data."""

import hashlib
import json
from pathlib import Path
from typing import Any

from services.market_data.schemas import StrictModel


class HoldoutArchiveProtocol(StrictModel):
    status: str
    symbol: str
    holdout_start_utc: str
    holdout_end_exclusive_utc: str
    required_daily_archives: tuple[str, ...]
    expected_sha256: dict[str, str] | None = None
    skipped: bool = False
    skip_reason: str | None = None


def inspect_archives(folder: Path, protocol: HoldoutArchiveProtocol) -> dict[str, Any]:
    if protocol.skipped:
        reason = protocol.skip_reason or "Operator skipped source archives"
        return {
            "status": "HOLDOUT_ARCHIVES_SKIPPED",
            "completeness": "OPERATOR_SKIPPED",
            "symbol": protocol.symbol,
            "holdout_start_utc": protocol.holdout_start_utc,
            "holdout_end_exclusive_utc": protocol.holdout_end_exclusive_utc,
            "required": list(protocol.required_daily_archives),
            "present": {},
            "missing": list(protocol.required_daily_archives),
            "mismatched": [],
            "skipped": True,
            "skip_reason": reason,
            "session_schedule": "UNVERIFIED",
            "research_import_eligible": False,
            "backtest_eligible": False,
            "execution_eligible": False,
            "empirical_acceptance": False,
            "note": (
                "Skipped archives are not a completed holdout, licensed rights, "
                "or empirical acceptance."
            ),
        }
    missing: list[str] = []
    mismatched: list[dict[str, str]] = []
    present: dict[str, dict[str, object]] = {}
    expected = protocol.expected_sha256 or {}
    for name in protocol.required_daily_archives:
        path = folder / name
        if not path.is_file():
            missing.append(name)
            continue
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        present[name] = {"sha256": digest, "bytes": path.stat().st_size}
        wanted = expected.get(name)
        if wanted and wanted != digest:
            mismatched.append({"name": name, "expected": wanted, "observed": digest})
    if missing:
        completeness = "INCOMPLETE"
        status = "AWAITING_SOURCE_TICKS"
    elif mismatched:
        completeness = "HASH_MISMATCH"
        status = "ARCHIVE_IDENTITY_MISMATCH"
    else:
        completeness = "COMPLETE_FILES"
        status = "FILES_PRESENT_REVIEW_REQUIRED"
    return {
        "status": status,
        "completeness": completeness,
        "symbol": protocol.symbol,
        "holdout_start_utc": protocol.holdout_start_utc,
        "holdout_end_exclusive_utc": protocol.holdout_end_exclusive_utc,
        "required": list(protocol.required_daily_archives),
        "present": present,
        "missing": missing,
        "mismatched": mismatched,
        "skipped": False,
        "skip_reason": None,
        "session_schedule": "UNVERIFIED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
        "empirical_acceptance": False,
        "note": (
            "File presence is not licensed rights, session completeness, or empirical acceptance."
        ),
    }


def public_holdout(folder: Path, protocol_path: Path) -> dict[str, Any]:
    report = inspect_protocol_file(folder, protocol_path)
    return {
        "status": report["status"],
        "completeness": report["completeness"],
        "symbol": report["symbol"],
        "holdout_start_utc": report["holdout_start_utc"],
        "holdout_end_exclusive_utc": report["holdout_end_exclusive_utc"],
        "required_count": len(report["required"]),
        "missing_count": len(report["missing"]),
        "skipped": bool(report["skipped"]),
        "skip_reason": report.get("skip_reason"),
        "session_schedule": "UNVERIFIED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
        "empirical_acceptance": False,
        "live_unlocked": False,
        "dispatch": "NOT_ATTEMPTED",
        "note": report["note"],
    }


def inspect_protocol_file(folder: Path, protocol_path: Path) -> dict[str, Any]:
    raw = protocol_path.read_bytes()
    if len(raw) > 128 * 1024:
        raise ValueError("Protocol file too large")
    protocol = HoldoutArchiveProtocol.model_validate(json.loads(raw))
    report = inspect_archives(folder, protocol)
    report["protocol_sha256"] = hashlib.sha256(raw).hexdigest()
    return report
