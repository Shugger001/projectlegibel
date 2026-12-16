from services.news.stored_files import inspect_folders
from tests.unit.test_news import snapshot


def test_forex_factory_shaped_dump_is_not_imported(tmp_path):
    (tmp_path / "forex-factory-week.json").write_text(
        '[{"title":"CPI","country":"USD","date":"2026-11-16T08:30:00-05:00"}]'
    )
    report = inspect_folders(tmp_path)
    assert report["status"] == "UNAUTHORIZED_LAYOUT"
    assert report["fetch"] == "NOT_ATTEMPTED"
    assert report["import"] == "NOT_ATTEMPTED"
    assert report["execution_eligible"] is False
    assert report["live_unlocked"] is False
    assert report["files"][0]["row_count"] == 1
    assert "CPI" not in str(report)


def test_attested_snapshot_still_cannot_trade(tmp_path):
    (tmp_path / "snapshot.json").write_text(snapshot().model_dump_json())
    report = inspect_folders(tmp_path)
    assert report["status"] == "SNAPSHOT_ATTESTED"
    assert report["execution_eligible"] is False
    assert report["import"] == "NOT_ATTEMPTED"
