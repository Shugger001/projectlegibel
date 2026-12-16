"""Durable final-test reservations for the supported offline training workflow."""

import hashlib
import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from apps.api.dashboard import require_schema
from apps.api.models import AuditRecord, ModelStudy
from services.backtesting.storage import lock_identity
from services.machine_learning.artifacts import ReviewedArchive, train_archive
from services.market_data.store import read_bounded


def implementation_identity() -> str:
    root = Path(__file__).resolve().parents[2]
    paths = sorted((root / "services/machine_learning").glob("*.py")) + [
        root / "services/backtesting/validation.py",
        root / "services/market_data/schemas.py",
        root / "services/risk_engine/schemas.py",
    ]
    return hashlib.sha256(b"".join(path.read_bytes() for path in paths)).hexdigest()


def run_study(
    engine: Engine, *, source: Path, expected_sha256: str, output: Path
) -> tuple[int, Path]:
    raw = read_bounded(source, 25 * 1024 * 1024)
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("Reviewed archive content hash mismatch")
    archive = ReviewedArchive.model_validate_json(raw)
    if not archive.label_review_attested:
        raise ValueError("Reviewed labels are required before reserving a test")
    # Dataset and physical test interval define the holdout, not the candidate model.
    key = hashlib.sha256(
        (
            archive.dataset_identity + archive.test_start.isoformat() + archive.test_end.isoformat()
        ).encode()
    ).hexdigest()
    implementation = implementation_identity()
    with Session(engine) as session:
        require_schema(session)
        lock_identity(session, "model-study:" + key)
        existing = session.scalar(select(ModelStudy).where(ModelStudy.study_key == key))
        if existing is not None:
            if (
                existing.input_sha256 != expected_sha256
                or existing.implementation_sha256 != implementation
            ):
                raise ValueError(
                    "Holdout already reserved for different frozen input or implementation"
                )
            if existing.state != "EVALUATED" or existing.artifact_sha256 is None:
                raise ValueError(
                    "Holdout is already reserved or failed; independent review is required"
                )
            path = output / f"{existing.artifact_sha256}.json"
            if (
                hashlib.sha256(read_bounded(path, 25 * 1024 * 1024)).hexdigest()
                != existing.artifact_sha256
            ):
                raise ValueError("Stored model artifact is unavailable or corrupted")
            if json.loads(path.read_bytes()).get("report") != existing.report:
                raise ValueError("Stored model report and artifact disagree")
            return existing.id, path
        reservation = ModelStudy(
            study_key=key,
            dataset_sha256=archive.dataset_identity,
            input_sha256=expected_sha256,
            implementation_sha256=implementation,
            test_start=archive.test_start,
            test_end=archive.test_end,
            state="RESERVED",
            artifact_sha256=None,
            report=None,
            failure_code=None,
        )
        session.add(reservation)
        session.flush()
        identifier = reservation.id
        session.add(
            AuditRecord(
                actor="offline_model_research",
                action="MODEL_HOLDOUT_RESERVED",
                target=f"model-study:{identifier}",
                explanation="Frozen input and implementation reserved before final-test evaluation. No approval or execution permission.",
            )
        )
        session.commit()
    # Reservation deliberately survives evaluation failure or process interruption.
    try:
        artifact = train_archive(source, expected_sha256=expected_sha256, output=output)
        payload: dict[str, Any] = json.loads(read_bounded(artifact, 25 * 1024 * 1024))
        if (
            implementation_identity() != implementation
            or payload.get("input_sha256") != expected_sha256
        ):
            raise ValueError("Frozen implementation or input changed during evaluation")
        if (
            payload["report"].get("status") != "DRAFT_OFFLINE_MODEL"
            or payload["report"].get("dataset_identity") != archive.dataset_identity
        ):
            raise ValueError("Unexpected model study scope or status")
        if (
            hashlib.sha256(artifact.read_bytes()).hexdigest() != artifact.stem
            or payload["report"].get("execution_eligible") is not False
        ):
            raise ValueError("Invalid completed research artifact")
        with Session(engine) as session:
            row = session.get(ModelStudy, identifier, with_for_update=True)
            if row is None or row.state != "RESERVED":
                raise ValueError("Model reservation state changed")
            row.state = "EVALUATED"
            row.artifact_sha256 = artifact.stem
            row.report = payload["report"]
            session.add(
                AuditRecord(
                    actor="offline_model_research",
                    action="MODEL_HOLDOUT_EVALUATED",
                    target=f"model-study:{identifier}",
                    explanation="DRAFT offline report recorded. Evaluated is not validated or approved.",
                )
            )
            session.commit()
        return identifier, artifact
    except Exception as exc:
        with Session(engine) as session:
            row = session.get(ModelStudy, identifier, with_for_update=True)
            if row is not None and row.state == "RESERVED":
                row.state = "FAILED"
                row.failure_code = type(exc).__name__[:100]
                session.add(
                    AuditRecord(
                        actor="offline_model_research",
                        action="MODEL_HOLDOUT_FAILED",
                        target=f"model-study:{identifier}",
                        explanation="Final-test reservation retained after failure; no automatic retry or approval.",
                    )
                )
                session.commit()
        raise


def public_index(engine: Engine) -> dict[str, Any]:
    """List reserved/evaluated/failed studies without report P&L or inference permission."""
    with Session(engine) as session:
        require_schema(session)
        rows = session.scalars(select(ModelStudy).order_by(ModelStudy.id)).all()
        studies: list[dict[str, Any]] = []
        for row in rows:
            if row.report is not None and (
                row.report.get("execution_eligible") is not False
                or row.report.get("status") != "DRAFT_OFFLINE_MODEL"
            ):
                raise ValueError("Unexpected model study report")
            studies.append(
                {
                    "id": row.id,
                    "study_state": row.state,
                    "validation_status": "DRAFT",
                    "input_sha256": row.input_sha256,
                    "implementation_sha256": row.implementation_sha256,
                    "artifact_sha256": row.artifact_sha256,
                    "failure_code": row.failure_code,
                    "execution_eligible": False,
                    "inference_eligible": False,
                }
            )
        return {
            "status": "DRAFT_OFFLINE_MODELS" if studies else "NO_MODEL_STUDIES",
            "study_count": len(studies),
            "studies": studies,
            "execution_eligible": False,
            "live_unlocked": False,
            "empirical_acceptance": False,
            "inference_eligible": False,
            "dispatch": "NOT_ATTEMPTED",
        }
