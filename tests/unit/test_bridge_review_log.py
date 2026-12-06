import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from services.mt5_bridge.review_log import append, history, record_review
from tests.market_helpers import NOW
from tests.unit.test_bridge_baseline import save, seed
from tests.unit.test_bridge_transport import pairing


def ready(folder):
    seed(folder)
    save(folder)
    seed(folder, NOW + timedelta(seconds=1))


def test_review_is_durable_deduplicated_and_redacted(tmp_path):
    ready(tmp_path)
    now = NOW + timedelta(seconds=1)
    assert record_review(tmp_path, pairing(), now)
    assert not record_review(tmp_path, pairing(), now)
    result = history(tmp_path, now)
    assert result["state"] == "VERIFIED_LOG" and result["total"] == 1
    assert result["records"][0]["state"] == "NO_ACTIVITY_MATCH"
    assert result["records"][0]["reviewed_deals"] == 0
    assert set(result["records"][0]) == {
        "sequence",
        "recorded_at",
        "state",
        "reviewed_deals",
        "difference",
        "currency",
    }
    assert result["execution_eligible"] is False and result["reconciliation"] == "UNVERIFIED"
    with sqlite3.connect(tmp_path / "reviews.sqlite") as db:
        body = db.execute("SELECT body FROM reviews").fetchone()[0]
    assert "baseline_archive" in body and "telemetry" in body and "inventory" in body
    assert pairing().secret.get_secret_value() not in body
    assert history(tmp_path, now)["total"] == 1  # Fresh reader after restart retains evidence.


@pytest.mark.parametrize("kind", ["body", "middle", "tail", "head"])
def test_altered_missing_or_truncated_records_fail_closed(kind, tmp_path):
    ready(tmp_path)
    value = {
        "recorded_at": NOW.isoformat(),
        "assessment": {
            "state": "TEST_ONLY",
            "execution_eligible": False,
            "reconciliation": "UNVERIFIED",
            "cashflow": None,
            "currency": "USD",
        },
    }
    path = tmp_path / "reviews.sqlite"
    for i in range(3):
        assert append(path, pairing(), str(i), value)
    with sqlite3.connect(path) as db:
        if kind == "body":
            db.execute("UPDATE reviews SET body='{}' WHERE seq=1")
        elif kind == "middle":
            db.execute("DELETE FROM reviews WHERE seq=2")
        elif kind == "tail":
            db.execute("DELETE FROM reviews WHERE seq=3")
        else:
            db.execute("UPDATE review_head SET digest='broken'")
    result = history(tmp_path, NOW)
    assert result["state"] == "UNAVAILABLE" and result["records"] == [] and result["total"] is None
    with pytest.raises(ValueError):
        append(path, pairing(), "new", value)


def test_concurrent_duplicate_writes_commit_one_record(tmp_path):
    ready(tmp_path)
    now = NOW + timedelta(seconds=1)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: record_review(tmp_path, pairing(), now), range(2)))
    assert sorted(results) == [False, True]
    assert history(tmp_path, now)["total"] == 1


def test_stale_evidence_is_never_logged_as_a_current_match(tmp_path):
    ready(tmp_path)
    assert not record_review(tmp_path, pairing(), NOW + timedelta(seconds=4))
    assert history(tmp_path, NOW)["state"] == "NOT_STARTED"


def test_failed_head_update_rolls_back_the_entire_append(tmp_path):
    ready(tmp_path)
    value = {
        "recorded_at": NOW.isoformat(),
        "assessment": {
            "state": "TEST_ONLY",
            "execution_eligible": False,
            "reconciliation": "UNVERIFIED",
            "cashflow": None,
            "currency": "USD",
        },
    }
    path = tmp_path / "reviews.sqlite"
    assert append(path, pairing(), "first", value)
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TRIGGER test_failure BEFORE UPDATE ON review_head BEGIN SELECT RAISE(ABORT, 'TEST_ONLY'); END"
        )
    with pytest.raises(sqlite3.IntegrityError):
        append(path, pairing(), "second", value)
    assert history(tmp_path, NOW)["total"] == 1


def test_capacity_requires_archival_without_deleting_evidence(tmp_path, monkeypatch):
    from services.mt5_bridge import review_log

    ready(tmp_path)
    value = {
        "recorded_at": NOW.isoformat(),
        "assessment": {
            "state": "TEST_ONLY",
            "execution_eligible": False,
            "reconciliation": "UNVERIFIED",
            "cashflow": None,
            "currency": "USD",
        },
    }
    monkeypatch.setattr(review_log, "MAX_RECORDS", 1)
    assert append(tmp_path / "reviews.sqlite", pairing(), "first", value)
    with pytest.raises(ValueError, match="archival"):
        append(tmp_path / "reviews.sqlite", pairing(), "second", value)
    result = history(tmp_path, NOW)
    assert result["total"] == 1 and result["archive_required"] is True
