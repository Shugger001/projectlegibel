"""Operator-facing blockers. Never invents percentages, acceptance, or live unlock."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from services.demo_integration.producers import public_producers
from services.execution.commands import snapshot_channel
from services.market_data.holdout_archives import public_holdout
from services.market_data.quality_report import public_quality
from services.mt5_bridge.observation_preflight import inspect as inspect_preflight
from services.mt5_bridge.observation_session import inspect as inspect_session
from services.news.stored_files import inspect_folders
from services.research.empirical_readiness import REQUIRED, from_evidence_dir

NEXT_ACTION = {
    "licensed_bid_ask_history": (
        "File a rights-attested tick/candle export you are entitled to store, with SHA-256."
    ),
    "historical_contract_specifications": (
        "File account-bound specs for the research window; current Help Center pages are not enough."
    ),
    "historical_commission_fees_slippage": (
        "File commission, swap/financing, conversion, and fill notes for that window."
    ),
    "historical_calendar_news": (
        "Import a rights-attested calendar snapshot; do not scrape Forex Factory."
    ),
    "historical_account_risk_evidence": (
        "File mode, leverage, currency, starting equity, and loss-limit observations."
    ),
    "validated_model_or_explicit_rule_only_scope": (
        "Write rule-only scope or keep model studies DRAFT and unapproved."
    ),
    "frozen_out_of_sample_plan": (
        "Write a new frozen holdout plan; November 15–20 remains operator-skipped."
    ),
    "reviewed_holdout_results": (
        "Independent review after licensed inputs exist. Conditional replay P&L is not acceptance."
    ),
}


def _section(
    name: str,
    *,
    state: str,
    evidence: str,
    blocker: str,
    next_action: str,
    requires_operator: bool,
) -> dict[str, Any]:
    return {
        "name": name,
        "state": state,
        "evidence": evidence,
        "blocker": blocker,
        "next_action": next_action,
        "requires_operator": requires_operator,
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
    }


def assess(
    *,
    now: datetime,
    root: Path,
) -> dict[str, Any]:
    empirical = from_evidence_dir(root / ".local/research/empirical-evidence")
    protocol = root / "configs/research/november-15-20-2026-holdout-archives.json"
    if protocol.is_file():
        holdout = public_holdout(root / ".local/research/exness-ticks", protocol)
    else:
        holdout = {"completeness": "UNAVAILABLE", "skipped": False}
    producers = public_producers(
        now=now,
        inventory_journal=root / ".local/bridge/inventory.sqlite",
    )
    session = inspect_session(
        now=now,
        telemetry_journal=root / ".local/bridge/telemetry.sqlite",
        inventory_journal=root / ".local/bridge/inventory.sqlite",
    )
    preflight = inspect_preflight(
        now=now,
        pairing=root / ".local/bridge/pairing.json",
        telemetry_journal=root / ".local/bridge/telemetry.sqlite",
        inventory_journal=root / ".local/bridge/inventory.sqlite",
    )
    channel = snapshot_channel(root / ".local/bridge/commands.sqlite")
    calendar = inspect_folders(root / ".local/research/calendar", root / ".local/calendar")
    quality = public_quality(root / ".local/research/exness-ticks")
    software = _section(
        "software",
        state="IMPLEMENTED",
        evidence="Local verify and GitHub Actions cover unit, integration, and frontend checks.",
        blocker="None for software compilation. Dispatch remains unarmed.",
        next_action="Keep using scripts/verify.py. Do not treat this as empirical acceptance.",
        requires_operator=False,
    )
    telemetry_current = session.get("observation_current") is True
    windows = _section(
        "windows_telemetry",
        state="CURRENT" if telemetry_current else "NOT_CURRENT",
        evidence=(
            f"telemetry={session.get('last_telemetry_state')} "
            f"inventory={session.get('last_inventory_state')}"
        ),
        blocker=(
            "No fresh authenticated telemetry and inventory inside the freshness windows."
            if not telemetry_current
            else "Observation is current but not trading permission."
        ),
        next_action=(
            "On Windows, start the observation sender with the private profile and pairing. "
            "This environment will not start it for you."
        ),
        requires_operator=not telemetry_current,
    )
    market = _section(
        "market_data",
        state=str(quality.get("status") or "UNAVAILABLE"),
        evidence=f"files={quality.get('file_count', 0)}",
        blocker="Licensed bid/ask history is not accepted. Diagnostics are not a dataset.",
        next_action=NEXT_ACTION["licensed_bid_ask_history"],
        requires_operator=True,
    )
    licensing = _section(
        "licensing",
        state="UNVERIFIED",
        evidence="rights_attestation remains unrecorded on ZIP intakes.",
        blocker="A ZIP filename is not a license.",
        next_action="Record rights only for sources you are entitled to store.",
        requires_operator=True,
    )
    costs = _section(
        "historical_costs",
        state=str(empirical["requirements"]["historical_commission_fees_slippage"]),
        evidence="Sidecar ACCEPTED is refused. Markers are unreviewed.",
        blocker="Historical commission, swap, conversion, and fill quality are not reviewed.",
        next_action=NEXT_ACTION["historical_commission_fees_slippage"],
        requires_operator=True,
    )
    news = _section(
        "calendar",
        state=str(calendar.get("status") or "UNAVAILABLE"),
        evidence="Stored calendar files are not an authorized live feed.",
        blocker="No rights-attested historical calendar snapshot for the research window.",
        next_action=NEXT_ACTION["historical_calendar_news"],
        requires_operator=True,
    )
    skipped = holdout.get("completeness") == "OPERATOR_SKIPPED"
    holdout_section = _section(
        "holdout",
        state="OPERATOR_SKIPPED" if skipped else str(holdout.get("completeness")),
        evidence="November 15–20 archives remain skipped by operator instruction.",
        blocker="Skipped archives are not an accepted holdout. A new frozen plan is required.",
        next_action=NEXT_ACTION["frozen_out_of_sample_plan"],
        requires_operator=True,
    )
    recon = _section(
        "reconciliation",
        state="UNVERIFIED",
        evidence="Standalone demo round-trip is not integrated-system acceptance.",
        blocker="Unbound activity, missing contemporaneous quotes, or incomplete lineage remain.",
        next_action="Do not dispatch. File broker history only as observation.",
        requires_operator=True,
    )
    empirical_section = _section(
        "empirical_acceptance",
        state=str(empirical["status"]),
        evidence=f"missing={len(empirical['missing'])} unreviewed={len(empirical['present_unreviewed'])}",
        blocker="All eight licensed items remain incomplete or unreviewed.",
        next_action="Follow docs/RESEARCH_BEFORE_TRADE.md. Do not self-declare ACCEPTED.",
        requires_operator=True,
    )
    live = _section(
        "live_trading_lock",
        state="LIVE_LOCKED",
        evidence=f"command_channel={channel.get('status')} armed={channel.get('channel_armed')}",
        blocker="Live unlock is not implemented as an automatic path.",
        next_action="None. Keep LIVE_LOCKED.",
        requires_operator=False,
    )
    items = [
        {
            "requirement": name,
            "state": empirical["requirements"][name],
            "next_action": NEXT_ACTION[name],
            "requires_operator": True,
            "empirical_acceptance": False,
        }
        for name in REQUIRED
    ]
    return {
        "status": "OPERATOR_READINESS",
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
        "dispatch": "NOT_ATTEMPTED",
        "command_channel_armed": False,
        "sections": [
            software,
            windows,
            market,
            licensing,
            costs,
            news,
            holdout_section,
            recon,
            empirical_section,
            live,
        ],
        "empirical_items": items,
        "preflight": preflight,
        "session": session,
        "producers": producers,
        "note": "Operator readiness is not a completion percentage and not live authorization.",
    }
