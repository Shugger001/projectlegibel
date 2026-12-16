from services.demo_integration.workflow import evaluate
from services.trading_engine.baseline import BaselineScalper
from tests.strategy_helpers import configuration, context


def test_locked_runtime_never_dispatches():
    candidate = BaselineScalper(configuration()).evaluate(context())
    assert candidate.outcome == "CANDIDATE"
    report = evaluate(
        candidate=candidate,
        risk={"approved": False, "reason_codes": ("MODE_LOCKED_OR_MISMATCH",)},
        runtime_mode="LIVE_LOCKED",
    )
    assert report["dispatch"] == "NOT_ATTEMPTED"
    assert report["execution_eligible"] is False
    assert report["live_unlocked"] is False
    assert report["blocked"] is True
    assert report["broker_evidence"] == "STALE_OR_UNAVAILABLE"
    assert report["calendar_evidence"] == "STALE_OR_UNAVAILABLE"
    assert report["producers"]["broker"]["execution_eligible"] is False
    assert report["socratic"]["status"] == "INCOMPLETE"
    assert report["socratic"]["execution_eligible"] is False
    assert report["reconciliation"] == "UNVERIFIED"
