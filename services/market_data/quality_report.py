"""Market-data quality inspector. Never manufactures licensed ticks or acceptance."""

from pathlib import Path
from typing import Any

from services.market_data.tick_review import public_diagnostics


def public_quality(folder: Path) -> dict[str, Any]:
    diagnostics = public_diagnostics(folder)
    return {
        "status": diagnostics.get("status") or "NO_STORED_DIAGNOSTICS",
        "file_count": diagnostics.get("file_count", 0),
        "files": diagnostics.get("files") or [],
        "price_basis": "BID_ASK_REQUIRED",
        "mid_price_substitution": "FORBIDDEN",
        "timezone": "UTC_REQUIRED",
        "session_schedule": "UNVERIFIED",
        "contract_specifications": "UNVERIFIED",
        "commission_schedule": "UNVERIFIED",
        "swap_financing": "UNVERIFIED",
        "slippage_assumptions": "EXPLICIT_ONLY",
        "historical_availability": "UNVERIFIED",
        "rights": "UNVERIFIED",
        "import": "NOT_ATTEMPTED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
        "dispatch": "NOT_ATTEMPTED",
        "note": (
            "Diagnostics are not a licensed dataset. Backtests must not substitute "
            "mid-price for executable bid/ask. Missing licensed history stays missing."
        ),
    }
