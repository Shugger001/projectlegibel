"""Read stored demo export/journal files. Never invents quotes or approves reconciliation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from services.demo_integration.journal import intended_prices, read_journal
from services.demo_integration.quality import QuoteSample, measure_export
from services.demo_integration.reconciliation import reconcile
from services.demo_integration.round_trip import DemoExport
from services.mt5_bridge.inventory import Inventory

LIMITS = {
    ".json": 2 * 1024 * 1024,
    ".jsonl": 256 * 1024,
}


def _locked(**extra: object) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "execution_eligible": False,
        "live_unlocked": False,
        "dispatch": "NOT_ATTEMPTED",
        "reconciliation": "UNVERIFIED",
        "empirical_acceptance": False,
        "note": "Stored fill comparison is not broker approval or empirical acceptance.",
    }
    payload.update(extra)
    return payload


def _empty_quality() -> dict[str, Any]:
    return {
        "status": "NO_FILL_EXPORT",
        "fills": [],
        "versus_submission": [],
        "execution_eligible": False,
    }


def _empty_lineage() -> dict[str, Any]:
    return {
        "lineage": "NO_FILL_EXPORT",
        "reconciliation": "UNVERIFIED",
        "execution_eligible": False,
        "reason_codes": ("NO_FILL_EXPORT",),
        "inventory": "UNAVAILABLE",
    }


def inspect_folder(folder: Path | None) -> dict[str, Any]:
    if folder is None or not folder.is_dir():
        return _locked(
            status="NO_STORED_EXPORT",
            quality=_empty_quality(),
            lineage=_empty_lineage(),
        )
    export = None
    journal = None
    inventory = None
    quotes: tuple[QuoteSample, ...] = ()
    for path in sorted(folder.iterdir()):
        if not path.is_file():
            continue
        limit = LIMITS.get(path.suffix)
        if limit is None:
            continue
        raw = path.read_bytes()
        if len(raw) > limit:
            continue
        if path.suffix == ".jsonl":
            try:
                journal = read_journal(path)
            except Exception:
                continue
            continue
        try:
            payload = json.loads(raw.decode())
        except (ValueError, UnicodeDecodeError):
            continue
        if path.name == "quotes.json" and isinstance(payload, list):
            try:
                quotes = tuple(QuoteSample.model_validate(item) for item in payload)
            except Exception:
                quotes = ()
            continue
        if not isinstance(payload, dict):
            continue
        if payload.get("kind") == "MT5_DEMO_DEAL_EXPORT":
            try:
                export = DemoExport.model_validate(payload)
            except Exception:
                continue
        elif "login" in payload and "deals" in payload:
            try:
                inventory = Inventory.model_validate(payload)
            except Exception:
                continue
    if export is None:
        return _locked(
            status="NO_STORED_EXPORT",
            quality=_empty_quality(),
            lineage=_empty_lineage(),
        )
    intended = intended_prices(journal) if journal is not None else None
    quality = measure_export(export, quotes, tick_size=None, intended=intended)
    lineage = reconcile(
        export,
        inventory=inventory,
        journal_position_ids=journal.position_ids if journal is not None else (),
    )
    lineage["reconciliation"] = "UNVERIFIED"
    lineage["execution_eligible"] = False
    quality["execution_eligible"] = False
    return _locked(
        status="STORED_DEMO_REVIEW",
        quality=quality,
        lineage=lineage,
    )


def public_review(folder: Path | None) -> dict[str, Any]:
    report = inspect_folder(folder)
    quality = dict(report.get("quality") or {})
    lineage = dict(report.get("lineage") or {})
    return _locked(
        status=str(report.get("status") or "NO_STORED_EXPORT"),
        quality_status=str(quality.get("status") or "NO_FILL_EXPORT"),
        fill_count=len(quality.get("fills") or []),
        lineage=str(lineage.get("lineage") or "NO_FILL_EXPORT"),
        inventory=str(lineage.get("inventory") or "UNAVAILABLE"),
        reason_codes=[str(item) for item in lineage.get("reason_codes") or ()],
    )
