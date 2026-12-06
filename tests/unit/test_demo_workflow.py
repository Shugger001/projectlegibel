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
        broker_current=True,
        calendar_current=True,
    )
    assert report["dispatch"] == "NOT_ATTEMPTED"
    assert report["execution_eligible"] is False
    assert report["live_unlocked"] is False
    assert report["blocked"] is True
    assert report["broker_evidence"] == "CURRENT"
    assert report["reconciliation"] == "UNVERIFIED"
