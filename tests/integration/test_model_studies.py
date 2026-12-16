import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import timedelta
from threading import Event

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from apps.api.config import Settings
from apps.api.main import create_app
from apps.api.models import AuditRecord, ModelStudy
from services.backtesting.reports import _encode
from services.machine_learning import studies
from tests.market_helpers import START
from tests.unit.test_machine_learning import samples

pytestmark = pytest.mark.integration


@pytest.fixture
def environment(database, tmp_path):
    engine, url = database
    with Session(engine) as session:
        before = set(session.scalars(select(ModelStudy.id)))
    source = tmp_path / "reviewed.json"
    payload = {
        "dataset_identity": "a" * 64,
        "target_description": "TEST_ONLY synthetic outcomes",
        "provenance": "TEST_ONLY",
        "label_review_attested": True,
        "train_start": START,
        "train_end": START + timedelta(minutes=20),
        "validation_start": START + timedelta(minutes=20),
        "validation_end": START + timedelta(minutes=40),
        "test_start": START + timedelta(minutes=40),
        "test_end": START + timedelta(minutes=60),
        "samples": [
            {
                k: v
                for k, v in asdict(replace(sample, symbol="TEST_EURUSD")).items()
                if k != "dataset_identity"
            }
            for sample in samples()
        ],
    }
    source.write_text(json.dumps(payload, default=_encode))
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    yield engine, url, source, digest, tmp_path / "models"
    with Session(engine) as session:
        identifiers = set(session.scalars(select(ModelStudy.id))) - before
        for identifier in identifiers:
            session.execute(
                delete(AuditRecord).where(AuditRecord.target == f"model-study:{identifier}")
            )
        session.execute(delete(ModelStudy).where(ModelStudy.id.in_(identifiers)))
        session.commit()


def test_release_is_idempotent_read_only_and_rejects_changed_inputs(environment, monkeypatch):
    engine, url, source, digest, output = environment
    identifier, artifact = studies.run_study(
        engine, source=source, expected_sha256=digest, output=output
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("Completed holdout must not train twice")

    monkeypatch.setattr(studies, "train_archive", forbidden)
    assert studies.run_study(engine, source=source, expected_sha256=digest, output=output) == (
        identifier,
        artifact,
    )
    with TestClient(create_app(Settings(_env_file=None, database_url=url), engine)) as client:
        response = client.get(f"/api/research/model-studies/{identifier}/report")
        assert response.status_code == 200
        report = response.json()["report"]
        assert report["study_state"] == "EVALUATED" and report["validation_status"] == "DRAFT"
        assert report["execution_eligible"] is False
        listed = client.get("/api/research/model-studies")
        assert listed.status_code == 200
        body = listed.json()
        assert body["execution_eligible"] is False
        assert body["inference_eligible"] is False
        assert body["live_unlocked"] is False
        assert body["dispatch"] == "NOT_ATTEMPTED"
        assert all("result" not in item and "net_pnl" not in item for item in body["studies"])
        assert any(
            item["id"] == identifier and item["study_state"] == "EVALUATED"
            for item in body["studies"]
        )
        assert client.get("/api/research/model-studies/2147483647/report").status_code == 404
    payload = json.loads(source.read_text())
    payload["target_description"] += " changed"
    source.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="different frozen"):
        studies.run_study(
            engine,
            source=source,
            expected_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
            output=output,
        )


def test_failure_retains_consumed_reservation(environment, monkeypatch):
    engine, _, source, digest, output = environment

    def failure(*args, **kwargs):
        raise RuntimeError("TEST_ONLY evaluation failure")

    monkeypatch.setattr(studies, "train_archive", failure)
    with pytest.raises(RuntimeError):
        studies.run_study(engine, source=source, expected_sha256=digest, output=output)
    with Session(engine) as session:
        row = session.scalar(select(ModelStudy).where(ModelStudy.input_sha256 == digest))
        assert row.state == "FAILED" and row.artifact_sha256 is None and row.report is None
        assert row.failure_code == "RuntimeError"
    with pytest.raises(ValueError, match="already reserved or failed"):
        studies.run_study(engine, source=source, expected_sha256=digest, output=output)


def test_interrupted_process_does_not_free_final_test(environment, monkeypatch):
    engine, _, source, digest, output = environment

    def interrupt(*args, **kwargs):
        raise SystemExit(99)

    monkeypatch.setattr(studies, "train_archive", interrupt)
    with pytest.raises(SystemExit):
        studies.run_study(engine, source=source, expected_sha256=digest, output=output)
    with pytest.raises(ValueError, match="already reserved or failed"):
        studies.run_study(engine, source=source, expected_sha256=digest, output=output)


def test_concurrent_job_cannot_evaluate_reserved_test(environment, monkeypatch):
    engine, _, source, digest, output = environment
    reserved, release = Event(), Event()
    original = studies.train_archive

    def paused(*args, **kwargs):
        reserved.set()
        assert release.wait(10)
        return original(*args, **kwargs)

    monkeypatch.setattr(studies, "train_archive", paused)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(
            studies.run_study, engine, source=source, expected_sha256=digest, output=output
        )
        try:
            assert reserved.wait(10)
            with pytest.raises(ValueError, match="already reserved or failed"):
                studies.run_study(engine, source=source, expected_sha256=digest, output=output)
        finally:
            release.set()
        identifier, artifact = future.result(timeout=10)
        assert identifier > 0 and artifact.exists()
