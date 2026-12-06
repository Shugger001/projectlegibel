"""Transactional research records in the existing backtest schema; no execution writes."""

import hashlib
import json
from dataclasses import asdict
from datetime import UTC
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from apps.api.dashboard import require_schema
from apps.api.models import AuditRecord, BacktestRun
from services.backtesting.experiments import ExperimentCase
from services.backtesting.reports import _encode
from services.backtesting.validation import Window


def lock_identity(session: Session, identity: str) -> None:
    key = int.from_bytes(hashlib.sha256(identity.encode()).digest()[:8], "big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})


def holdout_key(dataset_identity: str, window: Window) -> str:
    return hashlib.sha256(
        (
            dataset_identity
            + window.start.astimezone(UTC).isoformat()
            + window.end.astimezone(UTC).isoformat()
        ).encode()
    ).hexdigest()


def check_holdout(
    session: Session, *, key: str, configuration_sha256: str, implementation_sha256: str = ""
) -> None:
    """Call before test evaluation; retain this transaction's lock until records commit."""
    require_schema(session)
    lock_identity(session, "holdout:" + key)
    rows = session.scalars(
        select(BacktestRun).where(
            BacktestRun.evaluation_split == "TEST",
            BacktestRun.configuration["holdout_key"].as_string() == key,
        )
    )
    for row in rows:
        if (
            row.configuration.get("selected_configuration_sha256") != configuration_sha256
            or row.configuration.get("implementation_sha256", "") != implementation_sha256
        ):
            raise ValueError("Final test was already released for a different frozen configuration")


def persist_case(
    session: Session,
    *,
    strategy_id: int,
    dataset_identity: str,
    case: ExperimentCase,
    artifact_sha256: str,
    inputs: dict[str, Any],
    holdout: str | None = None,
) -> int:
    require_schema(session)
    lock_identity(session, "experiment:" + artifact_sha256)
    existing = session.scalar(
        select(BacktestRun).where(
            BacktestRun.configuration["artifact_sha256"].as_string() == artifact_sha256,
        )
    )
    if existing is not None:
        return existing.id
    report = json.loads(json.dumps(asdict(case.result), default=_encode, allow_nan=False))
    encoded_inputs = json.loads(json.dumps(inputs, default=_encode, allow_nan=False))
    row = BacktestRun(
        strategy_version_id=strategy_id,
        model_version_id=None,
        dataset_sha256=dataset_identity,
        started_at=case.window.start,
        ended_at=case.window.end,
        evaluation_split=case.split,
        configuration={
            "artifact_sha256": artifact_sha256,
            "inputs": encoded_inputs,
            "report": report,
            "holdout_key": holdout,
            "selected_configuration_sha256": inputs["configuration_sha256"],
            "implementation_sha256": inputs.get("implementation_sha256", ""),
            "execution_eligible": False,
            "research_only": True,
        },
        cost_assumptions={
            "economics": encoded_inputs["economics"],
            "slippage": encoded_inputs["slippage"],
            "slippage_multiplier": str(case.slippage_multiplier),
            "research_only": True,
        },
        status="RESEARCH_BLOCKED" if case.result.performance is None else "CONDITIONAL_RESEARCH",
    )
    session.add(row)
    session.flush()
    session.add(
        AuditRecord(
            actor="offline_backtesting",
            action="RESEARCH_EXPERIMENT_RECORDED",
            target=f"backtest:{row.id}",
            explanation="Reproducible offline research artifact recorded. No validated performance or execution permission.",
        )
    )
    return row.id
