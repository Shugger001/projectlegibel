import pytest

from services.execution.lifecycle import IllegalTransition, advance


def test_locked_runtime_cannot_retry_or_skip_to_fill():
    assert advance(None, "DISPATCH_BLOCKED") == "DISPATCH_BLOCKED"
    with pytest.raises(IllegalTransition):
        advance("DISPATCH_BLOCKED", "DISPATCHED")
    with pytest.raises(IllegalTransition):
        advance("DISPATCHED", "DISPATCHED")
    with pytest.raises(IllegalTransition):
        advance("AMBIGUOUS", "DISPATCHED")


def test_ambiguous_review_never_returns_to_dispatch():
    assert advance("AMBIGUOUS", "RECONCILING") == "RECONCILING"
    assert advance("RECONCILING", "RESOLVED_NO_FILL") == "RESOLVED_NO_FILL"
    with pytest.raises(IllegalTransition):
        advance("RESOLVED_NO_FILL", "AWAITING_DISPATCH")
