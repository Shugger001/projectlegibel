"""Future holdout workflow. November 15–20 remains operator-skipped, not accepted."""

from pathlib import Path
from typing import Any

from services.market_data.holdout_archives import public_holdout

REQUIRED = (
    "predeclared_interval",
    "frozen_strategy_configuration",
    "frozen_parameters",
    "frozen_model_hashes",
    "licensed_inputs",
    "cost_assumptions",
    "chronological_separation",
    "embargo",
    "independent_reviewer",
    "reproducible_results",
    "explicit_acceptance",
)


def inspect(*, folder: Path, protocol: Path) -> dict[str, Any]:
    skipped = {"completeness": "UNAVAILABLE", "skipped": False}
    if protocol.is_file():
        skipped = public_holdout(folder, protocol)
    return {
        "status": "NO_VALID_HOLDOUT",
        "november_15_20": skipped.get("completeness"),
        "november_15_20_skipped": bool(skipped.get("skipped"))
        or skipped.get("completeness") == "OPERATOR_SKIPPED",
        "new_plan": "MISSING",
        "required": list(REQUIRED),
        "repeated_tuning_against_holdout": "FORBIDDEN",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
        "dispatch": "NOT_ATTEMPTED",
        "note": (
            "Operator-skipped November 15–20 archives are not an accepted holdout. "
            "A new frozen plan needs licensed inputs before independent review."
        ),
    }
