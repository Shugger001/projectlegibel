"""Bounded, hash-pinned, point-in-time local research evidence. Not source authentication."""

import hashlib
from pathlib import Path

from pydantic import Field, model_validator

from services.backtesting.risk import HistoricalEvidence
from services.market_data.schemas import StrictModel, UTCStamp
from services.market_data.store import read_bounded
from services.trading_engine.schemas import ResearchSignal


class EvidenceRecord(StrictModel):
    available_at: UTCStamp
    valid_from: UTCStamp
    valid_until: UTCStamp
    evidence: HistoricalEvidence

    @model_validator(mode="after")
    def chronology(self) -> "EvidenceRecord":
        if self.valid_until <= self.valid_from:
            raise ValueError("Evidence validity must be a positive half-open interval")
        item = self.evidence
        stamps = [
            item.account.observed_at,
            item.account.tracking_epoch,
            item.contract.observed_at,
            item.market.observed_at,
            item.market.available_at,
            item.positions.observed_at,
        ]
        if item.contract.conversion_observed_at is not None:
            stamps.append(item.contract.conversion_observed_at)
        if item.news is not None:
            stamps.append(item.news.retrieved_at)
        if any(stamp > self.available_at for stamp in stamps):
            raise ValueError("Evidence cannot be available before its component records")
        if not item.provenance.strip():
            raise ValueError("Evidence provenance is required")
        return self


class EvidenceArchive(StrictModel):
    format_version: int = Field(default=1, ge=1, le=1)
    dataset_identity: str = Field(pattern=r"^[0-9a-f]{64}$")
    configuration_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    symbol: str = Field(min_length=1, max_length=40)
    account_ref: str = Field(min_length=1, max_length=100)
    provenance: str = Field(min_length=1, max_length=2000)
    records: tuple[EvidenceRecord, ...] = Field(min_length=1, max_length=10000)

    @model_validator(mode="after")
    def identities(self) -> "EvidenceArchive":
        if not self.provenance.strip():
            raise ValueError("Archive provenance is required")
        previous = None
        for record in self.records:
            item = record.evidence
            if (
                item.account.account_ref != self.account_ref
                or item.contract.account_ref != self.account_ref
                or item.positions.account_ref != self.account_ref
                or item.market.symbol != self.symbol
                or item.contract.symbol != self.symbol
                or item.account.mode != "BACKTEST"
            ):
                raise ValueError("Archive evidence identities must match its declared scope")
            if previous is not None and record.valid_from < previous.valid_until:
                raise ValueError("Evidence intervals must be sorted and nonoverlapping")
            previous = record
        return self


class ArchivedEvidenceSource:
    def __init__(self, archive: EvidenceArchive, *, sha256: str) -> None:
        self.archive = archive
        self.sha256 = sha256

    def at(self, signal: ResearchSignal, *, at: UTCStamp) -> HistoricalEvidence | None:
        if at.utcoffset() is None:
            raise ValueError("Evidence lookup requires an aware clock")
        if (
            signal.symbol != self.archive.symbol
            or signal.configuration_sha256 != self.archive.configuration_sha256
        ):
            return None
        for record in self.archive.records:
            if record.valid_from <= at < record.valid_until:
                return record.evidence if record.available_at <= at else None
        return None


def load_evidence(
    path: Path, *, expected_sha256: str, dataset_identity: str
) -> ArchivedEvidenceSource:
    raw = read_bounded(path, 25 * 1024 * 1024)
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_sha256:
        raise ValueError("Historical evidence content hash mismatch")
    archive = EvidenceArchive.model_validate_json(raw)
    if archive.dataset_identity != dataset_identity:
        raise ValueError("Historical evidence belongs to a different dataset")
    return ArchivedEvidenceSource(archive, sha256=digest)
