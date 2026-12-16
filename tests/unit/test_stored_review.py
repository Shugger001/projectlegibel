from services.demo_integration.stored_review import inspect_folder, public_review
from tests.unit.test_demo_reconciliation import complete_export


def test_missing_folder_stays_unverified(tmp_path):
    report = inspect_folder(tmp_path / "absent")
    assert report["status"] == "NO_STORED_EXPORT"
    assert report["reconciliation"] == "UNVERIFIED"
    assert report["execution_eligible"] is False
    assert report["live_unlocked"] is False
    assert public_review(None)["fill_count"] == 0


def test_stored_export_does_not_approve_reconciliation(tmp_path):
    (tmp_path / "export.json").write_text(complete_export().model_dump_json())
    report = inspect_folder(tmp_path)
    assert report["status"] == "STORED_DEMO_REVIEW"
    assert report["quality"]["status"] == "QUALITY_INCOMPLETE"
    assert report["lineage"]["lineage"] == "ROUND_TRIP_MATCHED"
    assert report["reconciliation"] == "UNVERIFIED"
    assert report["execution_eligible"] is False
    public = public_review(tmp_path)
    assert public["quality_status"] == "QUALITY_INCOMPLETE"
    assert public["reconciliation"] == "UNVERIFIED"
    assert public["live_unlocked"] is False
    assert public["dispatch"] == "NOT_ATTEMPTED"
