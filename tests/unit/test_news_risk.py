from datetime import timedelta

from services.news.risk import prepare_calendar_risk
from services.risk_engine.evaluation import evaluate_trade
from tests.risk_helpers import inputs
from tests.unit.test_news import TestProvider, event, snapshot


def prepare(value=None, **changes):
    data = inputs()
    return prepare_calendar_risk(
        TestProvider(snapshot() if value is None else value),
        contract=data["contract"],
        market=changes.pop("market", data["market"]),
        config=data["config"],
        now=data["now"],
        **changes,
    )


def test_clear_news_is_bound_to_source_policy_and_market_deadline():
    data = inputs()
    result = prepare()
    assert not result.assessment.restricted
    assert result.evidence.source == "TEST_ONLY"
    assert result.evidence.producer_policy_sha256 and result.evidence.snapshot_payload_sha256
    assert result.evidence.expires_at == data["now"] + timedelta(seconds=2)
    data["news"] = result.evidence
    assert evaluate_trade(**data).approved


def test_clear_evidence_expires_before_pre_news_boundary():
    data = inputs()
    value = snapshot((event(scheduled_at=data["now"] + timedelta(minutes=30, seconds=1)),))
    prepared = prepare(value)
    assert not prepared.assessment.restricted
    assert prepared.evidence.expires_at == data["now"] + timedelta(seconds=1)
    data["news"] = prepared.evidence
    data["now"] += timedelta(seconds=1)
    verdict = evaluate_trade(**data)
    assert not verdict.approved and "NEWS_ASSESSMENT_EXPIRED_OR_FUTURE" in verdict.reason_codes


def test_unverified_stability_and_relevant_news_cannot_clear_risk():
    data = inputs()
    for prepared in (
        prepare(market=None),
        prepare(snapshot((event(),))),
        prepare(snapshot(coverage_complete_attested=False)),
    ):
        assert prepared.evidence.restricted
        data["news"] = prepared.evidence
        assert not evaluate_trade(**data).approved


def test_failed_provider_is_not_retried_or_converted_to_clear_evidence():
    data = inputs()

    class Fails:
        calls = 0

        def snapshot(self, *, at):
            self.calls += 1
            raise OSError("TEST_ONLY")

    provider = Fails()
    prepared = prepare_calendar_risk(
        provider,
        contract=data["contract"],
        market=data["market"],
        config=data["config"],
        now=data["now"],
    )
    assert prepared.evidence is None and prepared.assessment.restricted
    assert provider.calls == 1
