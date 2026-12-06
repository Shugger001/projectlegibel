"""Point-in-time historical reads. No query can make a dataset live eligible."""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from sqlalchemy import select, true
from sqlalchemy.orm import Session

from apps.api.models import HistoricalCandle, HistoricalDataset, HistoricalTick
from services.market_data.schemas import OHLC, Candle, Tick
from services.market_data.store import verify_artifacts


@dataclass(frozen=True)
class StoredObservation:
    sequence: int
    observation: Candle | Tick


class HistoricalReader(Protocol):
    def read(
        self,
        dataset_id: int,
        *,
        decision_at: datetime,
        after_sequence: int = 0,
        limit: int = 100,
        observed_since: datetime | None = None,
    ) -> list[StoredObservation]: ...


class PostgresHistoricalReader:
    def __init__(self, session: Session, archive: Path) -> None:
        self.session = session
        self.archive = archive

    def read(
        self,
        dataset_id: int,
        *,
        decision_at: datetime,
        after_sequence: int = 0,
        limit: int = 100,
        observed_since: datetime | None = None,
    ) -> list[StoredObservation]:
        if decision_at.utcoffset() is None or after_sequence < 0 or not 1 <= limit <= 1000:
            raise ValueError(
                "Use an aware decision timestamp, nonnegative cursor and bounded limit"
            )
        if observed_since is not None and observed_since.utcoffset() is None:
            raise ValueError("Use an aware historical window start")
        decision_at = decision_at.astimezone(UTC)
        dataset = self.session.get(HistoricalDataset, dataset_id)
        if dataset is None:
            raise LookupError("Dataset not found")
        if dataset.validation_status != "ACCEPTED":
            raise ValueError("Dataset is quarantined")
        if not verify_artifacts(dataset, self.archive):
            raise ValueError("Historical artifacts unavailable or corrupted")
        result: list[StoredObservation] = []
        if dataset.kind == "CANDLES":
            rows = self.session.scalars(
                select(HistoricalCandle)
                .where(
                    HistoricalCandle.dataset_id == dataset_id,
                    HistoricalCandle.available_at <= decision_at,
                    HistoricalCandle.closed_at <= decision_at,
                    HistoricalCandle.completed.is_(True),
                    HistoricalCandle.sequence > after_sequence,
                    HistoricalCandle.opened_at >= observed_since
                    if observed_since is not None
                    else true(),
                )
                .order_by(HistoricalCandle.sequence)
                .limit(limit)
            )
            for row in rows:
                prices = {
                    basis: OHLC.model_validate(
                        {
                            field: getattr(row, f"{basis}_{field}")
                            for field in ("open", "high", "low", "close")
                        }
                    )
                    for basis in ("bid", "ask", "mid")
                    if getattr(row, basis + "_open") is not None
                }
                result.append(
                    StoredObservation(
                        row.sequence,
                        Candle(
                            opened_at=row.opened_at,
                            closed_at=row.closed_at,
                            available_at=row.available_at,
                            completed=row.completed,
                            **prices,
                        ),
                    )
                )
        else:
            ticks = self.session.scalars(
                select(HistoricalTick)
                .where(
                    HistoricalTick.dataset_id == dataset_id,
                    HistoricalTick.observed_at <= decision_at,
                    HistoricalTick.available_at <= decision_at,
                    HistoricalTick.sequence > after_sequence,
                    HistoricalTick.observed_at >= observed_since
                    if observed_since is not None
                    else true(),
                )
                .order_by(HistoricalTick.sequence)
                .limit(limit)
            )
            result.extend(
                StoredObservation(
                    row.sequence,
                    Tick(
                        observed_at=row.observed_at,
                        available_at=row.available_at,
                        bid=row.bid,
                        ask=row.ask,
                    ),
                )
                for row in ticks
            )
        return result
