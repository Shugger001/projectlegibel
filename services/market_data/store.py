"""Immutable artifacts and transactional, idempotent historical ingestion."""

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from apps.api.models import (
    AuditRecord,
    HistoricalCandle,
    HistoricalDataset,
    HistoricalTick,
    MarketDataReference,
    SystemEvent,
)
from packages.shared_schemas.database import SCHEMA_REVISION
from services.market_data.providers import MAX_FILE_BYTES, ProviderError
from services.market_data.schemas import Candle, Manifest, ValidationReport
from services.market_data.validation import validate


@dataclass(frozen=True)
class ImportResult:
    dataset_id: int
    duplicate: bool
    report: ValidationReport


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def read_bounded(path: Path, limit: int = MAX_FILE_BYTES) -> bytes:
    with path.open("rb") as stream:
        value = stream.read(limit + 1)
    if len(value) > limit:
        raise ProviderError("FILE_SIZE_LIMIT")
    return value


def load_manifest(path: Path) -> Manifest:
    def unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj: dict[str, Any] = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("Duplicate JSON manifest key")
            obj[key] = value
        return obj

    return Manifest.model_validate(
        json.loads(read_bounded(path, 128 * 1024), object_pairs_hook=unique_pairs)
    )


def preserve(root: Path, name: str, value: bytes) -> None:
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = root / name
    if target.exists():
        if target.read_bytes() != value:
            raise ValueError("Artifact integrity failure")
        return
    descriptor, temporary = tempfile.mkstemp(dir=root)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, target)
        except FileExistsError:
            if target.read_bytes() != value:
                raise ValueError("Artifact integrity failure") from None
    finally:
        os.unlink(temporary)


def import_dataset(
    engine: Engine, *, raw: bytes, manifest: Manifest, archive: Path, now: datetime
) -> ImportResult:
    if len(raw) > MAX_FILE_BYTES:
        raise ProviderError("FILE_SIZE_LIMIT")
    canonical = manifest.model_dump_json().encode()
    artifact_sha, manifest_sha = digest(raw), digest(canonical)
    identity = digest(f"{artifact_sha}:{manifest_sha}:1.0.0".encode())
    # Preserve exact file bytes and canonical metadata before committing their references.
    preserve(archive, artifact_sha + ".csv", raw)
    preserve(archive, manifest_sha + ".json", canonical)
    with Session(engine) as session:
        if (
            session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            != SCHEMA_REVISION
        ):
            raise ValueError("Schema upgrade required")
        previous = session.scalar(
            select(HistoricalDataset).where(HistoricalDataset.identity_sha256 == identity)
        )
        if previous:
            return ImportResult(
                previous.id, True, ValidationReport.model_validate(previous.validation_report)
            )
    report, observations = validate(raw, manifest, now=now)
    try:
        with Session(engine, expire_on_commit=False) as session, session.begin():
            reference = None
            if report.status == "ACCEPTED":
                reference = MarketDataReference(
                    symbol=manifest.symbol,
                    source=manifest.source,
                    artifact_sha256=artifact_sha,
                    timeframe=manifest.timeframe or "TICK",
                    price_basis=manifest.price_basis,
                    historical=True,
                    completed=True,
                    observed_at=max(
                        o.opened_at if isinstance(o, Candle) else o.observed_at
                        for o in observations
                    ),
                    available_at=max(o.available_at for o in observations),
                )
                session.add(reference)
                session.flush()
            dataset = HistoricalDataset(
                identity_sha256=identity,
                artifact_sha256=artifact_sha,
                manifest_sha256=manifest_sha,
                source=manifest.source,
                symbol=manifest.symbol,
                kind=manifest.kind,
                price_basis=manifest.price_basis,
                timeframe=manifest.timeframe,
                period_start=manifest.period_start,
                period_end=manifest.period_end,
                retrieved_at=manifest.retrieved_at,
                validation_status=report.status,
                validator_version=report.validator_version,
                row_count=report.row_count,
                error_count=report.error_count,
                issue_codes=sorted({i.code for i in report.issues}),
                manifest=manifest.model_dump(mode="json"),
                validation_report=report.model_dump(mode="json"),
                market_data_reference_id=reference.id if reference else None,
            )
            session.add(dataset)
            session.flush()
            if report.status == "ACCEPTED":
                for sequence, observation in enumerate(observations, 1):
                    if isinstance(observation, Candle):
                        prices = {
                            f"{basis}_{field}": getattr(ohlc, field)
                            for basis in ("bid", "ask", "mid")
                            if (ohlc := getattr(observation, basis)) is not None
                            for field in ("open", "high", "low", "close")
                        }
                        session.add(
                            HistoricalCandle(
                                dataset_id=dataset.id,
                                sequence=sequence,
                                opened_at=observation.opened_at,
                                closed_at=observation.closed_at,
                                available_at=observation.available_at,
                                completed=observation.completed,
                                **prices,
                            )
                        )
                    else:
                        session.add(
                            HistoricalTick(
                                dataset_id=dataset.id,
                                sequence=sequence,
                                observed_at=observation.observed_at,
                                available_at=observation.available_at,
                                bid=observation.bid,
                                ask=observation.ask,
                            )
                        )
                    if sequence % 1000 == 0:
                        session.flush()
            session.add(
                SystemEvent(
                    code="MARKET_DATA_" + report.status,
                    message=f"Historical dataset {dataset.id}: {report.row_count} parsed rows; {report.error_count} validation errors. Not live eligible.",
                )
            )
            session.add(
                AuditRecord(
                    actor="local-import-cli",
                    action="HISTORICAL_DATA_IMPORT",
                    target=f"dataset:{dataset.id}",
                    explanation=f"Immutable source artifact {artifact_sha}; validation {report.status}.",
                )
            )
            session.flush()
            result = ImportResult(dataset.id, False, report)
        return result
    except IntegrityError:
        # A concurrent identical import may already have committed. Never mask unrelated failures.
        with Session(engine) as session:
            existing = session.scalar(
                select(HistoricalDataset).where(HistoricalDataset.identity_sha256 == identity)
            )
            if existing is None:
                raise
            return ImportResult(
                existing.id, True, ValidationReport.model_validate(existing.validation_report)
            )


def verify_artifacts(dataset: HistoricalDataset, archive: Path) -> bool:
    try:
        canonical = Manifest.model_validate(dataset.manifest).model_dump_json().encode()
        identity = digest(
            f"{dataset.artifact_sha256}:{dataset.manifest_sha256}:{dataset.validator_version}".encode()
        )
        return (
            digest(canonical) == dataset.manifest_sha256
            and identity == dataset.identity_sha256
            and digest(read_bounded(archive / (dataset.artifact_sha256 + ".csv")))
            == dataset.artifact_sha256
            and digest(read_bounded(archive / (dataset.manifest_sha256 + ".json"), 128 * 1024))
            == dataset.manifest_sha256
        )
    except (OSError, ProviderError, ValueError):
        return False
