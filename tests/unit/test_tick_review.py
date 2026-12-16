import json
import sqlite3

import pytest

from services.market_data.exness_ticks import stage
from services.market_data.tick_review import public_diagnostics, review
from tests.unit.test_exness_tick_staging import HEADER, ROW, archive


def test_review_distinguishes_conflicting_duplicates_without_editing(tmp_path):
    source = archive(tmp_path, HEADER + ROW * 2 + ROW.replace("1.13265", "1.13266"))
    output = tmp_path / "stage.sqlite"
    stage(source, output, symbol="EURUSD", year=2026, month=10)
    before = output.read_bytes()
    result = review(output)
    assert result["rows"] == 3
    assert result["adjacent_same_timestamp_same_price"] == 1
    assert result["adjacent_same_timestamp_changed_price"] == 1
    assert result["duplicate_timestamp_groups"] == result["conflicting_timestamp_groups"] == 1
    assert result["prices_over_10_decimal_places"] == 3
    assert result["rounding"] == "NONE" and result["backtest_eligible"] is False
    assert output.read_bytes() == before


def test_review_reports_observed_gap_without_certifying_session(tmp_path):
    source = archive(tmp_path, HEADER + ROW + ROW.replace("00:00:01.069", "01:00:01.069"))
    output = tmp_path / "stage.sqlite"
    stage(source, output, symbol="EURUSD", year=2026, month=10)
    result = review(output)
    assert result["longest_gaps"][0]["seconds"] == 3600
    assert result["session_schedule"] == "UNVERIFIED"


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM raw_ticks WHERE sequence=1",
        "UPDATE raw_ticks SET ask_text='0'",
        "UPDATE raw_ticks SET timestamp_text='2026-11-01 00:00:00.000Z'",
    ],
)
def test_corrupt_staging_rejected(tmp_path, sql):
    source = archive(tmp_path, HEADER + ROW * 2)
    output = tmp_path / "stage.sqlite"
    stage(source, output, symbol="EURUSD", year=2026, month=10)
    with sqlite3.connect(output) as db:
        db.execute(sql)
    with pytest.raises(ValueError):
        review(output)


def test_public_diagnostics_cannot_import_or_unlock(tmp_path):
    empty = public_diagnostics(tmp_path / "missing")
    assert empty["status"] == "NO_STORED_DIAGNOSTICS"
    assert empty["import"] == "NOT_ATTEMPTED"
    assert empty["live_unlocked"] is False
    staging = tmp_path / "stage.sqlite"
    stage(archive(tmp_path, HEADER + ROW * 2), staging, symbol="EURUSD", year=2026, month=10)
    folder = tmp_path / "diagnostics"
    folder.mkdir()
    (folder / "EURUSD-2026-10.raw.diagnostics.json").write_text(json.dumps(review(staging)))
    report = public_diagnostics(folder)
    assert report["status"] == "DIAGNOSTICS_ONLY_REVIEW_REQUIRED"
    assert report["files"][0]["rows"] == 2
    assert report["research_import_eligible"] is False
    assert report["backtest_eligible"] is False
    assert report["execution_eligible"] is False
    unlocked = folder / "BAD.raw.diagnostics.json"
    unlocked.write_text(json.dumps({**review(staging), "backtest_eligible": True}))
    blocked = public_diagnostics(folder)
    assert blocked["status"] == "DIAGNOSTICS_UNUSABLE"
    assert blocked["live_unlocked"] is False
