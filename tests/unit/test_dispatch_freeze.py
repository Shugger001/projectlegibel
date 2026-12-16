from services.execution.recovery import snapshot_freeze


def test_missing_engine_forbids_retry():
    report = snapshot_freeze()
    assert report["status"] == "NO_AMBIGUOUS_INTENTS"
    assert report["retry_permitted"] is False
    assert report["execution_eligible"] is False
    assert report["live_unlocked"] is False
    assert report["reconciliation"] == "UNVERIFIED"
    assert report["dispatch"] == "NOT_ATTEMPTED"
