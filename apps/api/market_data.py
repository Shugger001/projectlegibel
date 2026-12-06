"""Read-only import diagnostics and bounded point-in-time observation access."""

from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import AwareDatetime, BaseModel
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from apps.api.dashboard import require_schema
from apps.api.models import HistoricalDataset
from services.market_data.repository import PostgresHistoricalReader, StoredObservation
from services.market_data.schemas import ValidationReport
from services.market_data.store import verify_artifacts


class HistoricalBatch(BaseModel):
    dataset_id: int
    decision_at: datetime
    records: list[StoredObservation]
    next_after_sequence: int | None
    historical_only: bool = True
    live_eligible: bool = False


class DatasetDiagnostics(BaseModel):
    dataset_id: int
    report: ValidationReport
    artifacts_intact: bool
    artifact_sha256: str
    manifest_sha256: str


def create_market_data_router(engine: Engine, archive: Path) -> APIRouter:
    router = APIRouter(prefix="/api/market-data", tags=["historical research"])

    @router.get("/datasets/{dataset_id}/report", response_model=DatasetDiagnostics)
    def diagnostics(dataset_id: int) -> DatasetDiagnostics:
        try:
            with Session(engine) as session:
                require_schema(session)
                dataset = session.get(HistoricalDataset, dataset_id)
                if dataset is None:
                    raise HTTPException(404, "Dataset not found")
                return DatasetDiagnostics(
                    dataset_id=dataset_id,
                    artifact_sha256=dataset.artifact_sha256,
                    manifest_sha256=dataset.manifest_sha256,
                    report=ValidationReport.model_validate(dataset.validation_report),
                    artifacts_intact=verify_artifacts(dataset, archive),
                )
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, "Historical diagnostics unavailable") from None

    @router.get("/datasets/{dataset_id}/observations", response_model=HistoricalBatch)
    def observations(
        dataset_id: int,
        decision_at: AwareDatetime,
        limit: Annotated[int, Query(ge=1, le=1000)] = 100,
        after_sequence: Annotated[int, Query(ge=0)] = 0,
    ) -> HistoricalBatch:
        try:
            with Session(engine) as session:
                require_schema(session)
                rows = PostgresHistoricalReader(session, archive).read(
                    dataset_id, decision_at=decision_at, after_sequence=after_sequence, limit=limit
                )
            return HistoricalBatch(
                dataset_id=dataset_id,
                decision_at=decision_at,
                records=rows,
                next_after_sequence=rows[-1].sequence if len(rows) == limit else None,
            )
        except LookupError:
            raise HTTPException(404, "Dataset not found") from None
        except ValueError:
            raise HTTPException(
                409, "Dataset quarantined or historical artifacts unavailable"
            ) from None
        except Exception:
            raise HTTPException(503, "Historical observations unavailable") from None

    return router
