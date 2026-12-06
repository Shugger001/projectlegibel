import hashlib
from dataclasses import replace
from datetime import timedelta

import pytest
from pydantic import ValidationError

from services.backtesting.evidence import EvidenceArchive, EvidenceRecord, load_evidence
from services.trading_engine.baseline import BaselineScalper
from tests.strategy_helpers import configuration, context
from tests.unit.test_backtest_simulation import TestSource


def fixture():
    data = context(count=22)
    signal = BaselineScalper(configuration()).evaluate(data).signal
    at = signal.decision_at
    evidence = TestSource().at(signal, at=at)
    record = EvidenceRecord(
        available_at=at, valid_from=at, valid_until=at + timedelta(seconds=5), evidence=evidence
    )
    archive = EvidenceArchive(
        dataset_identity=data.dataset_identity_sha256,
        configuration_sha256=signal.configuration_sha256,
        symbol=signal.symbol,
        account_ref=evidence.account.account_ref,
        provenance="TEST_ONLY",
        records=(record,),
    )
    return signal, archive


def test_archive_round_trip_hash_dataset_and_clock_binding(tmp_path):
    signal, archive = fixture()
    path = tmp_path / "evidence.json"
    path.write_text(archive.model_dump_json())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    source = load_evidence(path, expected_sha256=digest, dataset_identity="a" * 64)
    assert source.at(signal, at=signal.decision_at) == archive.records[0].evidence
    assert source.at(signal, at=signal.decision_at - timedelta(seconds=1)) is None
    assert source.at(signal, at=signal.decision_at + timedelta(seconds=5)) is None
    assert (
        source.at(
            signal.model_copy(update={"configuration_sha256": "b" * 64}), at=signal.decision_at
        )
        is None
    )
    with pytest.raises(ValueError, match="hash mismatch"):
        load_evidence(path, expected_sha256="0" * 64, dataset_identity="a" * 64)
    with pytest.raises(ValueError, match="different dataset"):
        load_evidence(path, expected_sha256=digest, dataset_identity="b" * 64)


def test_future_available_record_is_never_selected(tmp_path):
    signal, archive = fixture()
    record = archive.records[0].model_copy(
        update={"available_at": signal.decision_at + timedelta(seconds=2)}
    )
    archive = archive.model_copy(update={"records": (record,)})
    path = tmp_path / "future.json"
    path.write_text(archive.model_dump_json())
    source = load_evidence(
        path,
        expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        dataset_identity="a" * 64,
    )
    assert source.at(signal, at=signal.decision_at) is None
    assert source.at(signal, at=signal.decision_at + timedelta(seconds=2)) is not None


def test_component_cannot_predate_envelope_availability():
    _, archive = fixture()
    record = archive.records[0]
    with pytest.raises(ValidationError, match="component"):
        EvidenceRecord.model_validate(
            {**record.model_dump(), "available_at": record.available_at - timedelta(seconds=1)}
        )


def test_overlaps_and_identity_mismatch_are_rejected():
    _, archive = fixture()
    with pytest.raises(ValidationError, match="nonoverlapping"):
        EvidenceArchive.model_validate(
            {**archive.model_dump(), "records": (archive.records[0], archive.records[0])}
        )
    record = archive.records[0]
    wrong = replace(
        record.evidence, contract=record.evidence.contract.model_copy(update={"symbol": "OTHER"})
    )
    with pytest.raises(ValidationError, match="identities"):
        EvidenceArchive.model_validate(
            {**archive.model_dump(), "records": (record.model_copy(update={"evidence": wrong}),)}
        )


def test_loaded_archive_runs_through_central_risk_and_simulation(tmp_path):
    from decimal import Decimal

    from services.backtesting.risk import CentralRiskGate
    from services.risk_engine.schemas import RiskConfig
    from tests.unit.test_backtest_simulation import ECONOMICS, run

    _, archive = fixture()
    path = tmp_path / "source.json"
    path.write_text(archive.model_dump_json())
    source = load_evidence(
        path,
        expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        dataset_identity="a" * 64,
    )
    gate = CentralRiskGate(
        source, economics=ECONOMICS, slippage=Decimal(".00001"), config=RiskConfig()
    )
    report = run(gate, context(count=25))
    assert report.trades and report.assessments[0].approved
    assert report.historical_evidence[0] == archive.records[0].evidence
    assert not report.execution_eligible
