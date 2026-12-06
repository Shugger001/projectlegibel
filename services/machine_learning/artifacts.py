"""Data-only, immutable research artifacts. Never unpickle model inputs."""

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from pydantic import Field

from services.backtesting.reports import _encode
from services.backtesting.validation import Window
from services.machine_learning.research import CandidateSample, train_and_evaluate
from services.machine_learning.walk_forward import ModelWalkPlan, evaluate_walk_forward
from services.market_data.schemas import StrictModel, UTCStamp
from services.market_data.store import read_bounded
from services.risk_engine.schemas import Money


class ReviewedSample(StrictModel):
    sample_id: str = Field(min_length=1, max_length=100)
    decision_at: UTCStamp
    label_available_at: UTCStamp
    features: tuple[float, ...] = Field(min_length=6, max_length=6)
    net_outcome: Money
    symbol: str = Field(default="UNSPECIFIED", min_length=1, max_length=40)


class ReviewedArchive(StrictModel):
    dataset_identity: str = Field(pattern=r"^[0-9a-f]{64}$")
    target_description: str = Field(min_length=1, max_length=2000)
    provenance: str = Field(min_length=1, max_length=2000)
    label_review_attested: bool = False
    source_artifact_sha256: tuple[str, ...] = Field(default=(), max_length=100)
    train_start: UTCStamp
    train_end: UTCStamp
    validation_start: UTCStamp
    validation_end: UTCStamp
    test_start: UTCStamp
    test_end: UTCStamp
    samples: tuple[ReviewedSample, ...] = Field(min_length=60, max_length=10000)


def train_archive(
    path: Path, *, expected_sha256: str, output: Path, walk_plan: ModelWalkPlan | None = None
) -> Path:
    raw = read_bounded(path, 25 * 1024 * 1024)
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_sha256:
        raise ValueError("Reviewed sample archive hash mismatch")
    archive = ReviewedArchive.model_validate_json(raw)
    if not archive.label_review_attested or not archive.provenance.strip():
        raise ValueError("Reviewed label provenance must be explicitly attested")
    samples = tuple(
        CandidateSample(
            sample.sample_id,
            archive.dataset_identity,
            sample.decision_at,
            sample.label_available_at,
            sample.features,
            sample.net_outcome,
            sample.symbol,
        )
        for sample in archive.samples
    )
    training = Window(archive.train_start, archive.train_end)
    validation = Window(archive.validation_start, archive.validation_end)
    testing = Window(archive.test_start, archive.test_end)
    if not training.end <= validation.start or not validation.end <= testing.start:
        raise ValueError("Archive splits must be chronological and disjoint")
    if walk_plan is None:
        report = train_and_evaluate(
            samples,
            train=training,
            validation=validation,
            test=testing,
            dataset_identity=archive.dataset_identity,
            target_description=archive.target_description,
        )
    else:
        report = evaluate_walk_forward(
            samples,
            plan=walk_plan,
            development=Window(training.start, validation.end),
            reserved_test=testing,
            dataset_identity=archive.dataset_identity,
            target_description=archive.target_description,
        )
    root = Path(__file__).parent
    sources = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.glob("*.py"))
    }
    payload: dict[str, Any] = {
        "format_version": 1,
        "input_sha256": digest,
        "provenance": archive.provenance,
        "implementation": sources,
        "report": report,
        "source_authentication": "DECLARED_NOT_INDEPENDENTLY_AUTHENTICATED",
        "source_artifact_sha256": archive.source_artifact_sha256,
    }
    encoded = json.dumps(
        payload, sort_keys=True, default=_encode, allow_nan=False, separators=(",", ":")
    ).encode()
    identity = hashlib.sha256(encoded).hexdigest()
    output.mkdir(parents=True, exist_ok=True)
    destination = output / f"{identity}.json"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=output, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, destination)
        except FileExistsError:
            if destination.read_bytes() != encoded:
                raise ValueError("Model artifact integrity failure") from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return destination
