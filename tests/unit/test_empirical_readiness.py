from services.research.empirical_readiness import assess, from_evidence_dir


def test_default_empirical_acceptance_is_blocked():
    report = assess()
    assert report["status"] == "BLOCKED"
    assert report["empirical_acceptance"] is False
    assert report["live_unlocked"] is False
    assert "licensed_bid_ask_history" in report["missing"]


def test_present_markers_are_review_ready_not_accepted(tmp_path):
    for name in (
        "licensed_bid_ask_history",
        "historical_contract_specifications",
        "historical_commission_fees_slippage",
        "historical_calendar_news",
        "historical_account_risk_evidence",
        "validated_model_or_explicit_rule_only_scope",
        "frozen_out_of_sample_plan",
        "reviewed_holdout_results",
    ):
        (tmp_path / f"{name}.present").write_text("TEST_ONLY owner marker")
    report = from_evidence_dir(tmp_path)
    assert report["status"] == "READY_FOR_HUMAN_REVIEW"
    assert report["empirical_acceptance"] is False
    assert report["execution_eligible"] is False
