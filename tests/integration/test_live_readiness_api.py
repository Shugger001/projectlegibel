import pytest

from tests.integration.test_domain import client_for

pytestmark = pytest.mark.integration


def test_live_readiness_endpoint_cannot_unlock_trading(database):
    engine, url = database
    with client_for(engine, url) as client:
        response = client.get("/api/research/live-readiness")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "LIVE_LOCKED"
        assert body["live_unlocked"] is False
        assert body["execution_eligible"] is False
        assert body["command_channel_armed"] is False
        assert body["empirical_acceptance"] is False
        assert body["framework"]["live_mode_unlock"] is False
        assert body["producers"]["broker"]["execution_eligible"] is False
        assert body["producers"]["calendar"]["execution_eligible"] is False
        assert body["producers"]["broker"]["live_unlocked"] is False
        assert body["socratic_gate"]["execution_eligible"] is False
        assert body["socratic_gate"]["live_unlocked"] is False
        assert body["external_stack"]["execution_eligible"] is False
        assert body["external_stack"]["libraries"]["alpaca"]["orders"] == "REFUSED"
        assert body["intent_ledger"]["execution_eligible"] is False
        assert body["intent_ledger"]["live_unlocked"] is False
        assert body["intent_ledger"]["dispatch"] == "NOT_ATTEMPTED"
        empirical = client.get("/api/research/empirical-readiness")
        assert empirical.status_code == 200
        assert empirical.json()["empirical_acceptance"] is False
        assert empirical.json()["live_unlocked"] is False
        assert "licensed_bid_ask_history" in empirical.json()["missing"]
        holdout = client.get("/api/research/holdout-archives")
        assert holdout.status_code == 200
        assert holdout.json()["completeness"] == "OPERATOR_SKIPPED"
        assert holdout.json()["empirical_acceptance"] is False
        assert holdout.json()["live_unlocked"] is False
        producers = client.get("/api/research/observation-producers")
        assert producers.status_code == 200
        assert producers.json()["write"] == "NOT_ATTEMPTED"
        assert producers.json()["ingest"] == "TELEMETRY_ONLY"
        assert producers.json()["live_unlocked"] is False
        channel = client.get("/api/research/command-channel")
        assert channel.status_code == 200
        assert channel.json()["status"] == "CHANNEL_NOT_ARMED"
        assert channel.json()["channel_armed"] is False
        assert channel.json()["broker_contacted"] is False
        calendar_files = client.get("/api/research/calendar-files")
        assert calendar_files.status_code == 200
        stored = calendar_files.json()
        assert stored["fetch"] == "NOT_ATTEMPTED"
        assert stored["import"] == "NOT_ATTEMPTED"
        assert stored["execution_eligible"] is False
        assert stored["live_unlocked"] is False
        freeze = client.get("/api/research/dispatch-freeze")
        assert freeze.status_code == 200
        assert freeze.json()["retry_permitted"] is False
        assert freeze.json()["live_unlocked"] is False
        assert freeze.json()["reconciliation"] == "UNVERIFIED"
        protocols = client.get("/api/research/holdout-protocols")
        assert protocols.status_code == 200
        assert protocols.json()["empirical_acceptance"] is False
        assert protocols.json()["live_unlocked"] is False
        assert protocols.json()["backtest_eligible"] is False
        sessions = client.get("/api/research/session-selection")
        assert sessions.status_code == 200
        assert sessions.json()["empirical_acceptance"] is False
        assert sessions.json()["backtest_eligible"] is False
        assert sessions.json()["live_unlocked"] is False
        preflight = client.get("/api/research/replay-preflight")
        assert preflight.status_code == 200
        assert preflight.json()["availability"] == "UNVERIFIED"
        assert preflight.json()["backtest_eligible"] is False
        assert preflight.json()["live_unlocked"] is False
        scripts = client.get("/api/research/replay-scripts")
        assert scripts.status_code == 200
        assert scripts.json()["empirical_acceptance"] is False
        assert scripts.json()["execution_eligible"] is False
        assert scripts.json()["live_unlocked"] is False
        replays = client.get("/api/research/conditional-replays")
        assert replays.status_code == 200
        assert replays.json()["actual_fills_verified"] is False
        assert replays.json()["empirical_acceptance"] is False
        assert replays.json()["live_unlocked"] is False
        audits = client.get("/api/research/quote-audits")
        assert audits.status_code == 200
        assert audits.json()["actual_fills_verified"] is False
        assert audits.json()["reconciliation"] == "UNVERIFIED"
        assert audits.json()["live_unlocked"] is False
        notes = client.get("/api/research/broker-notes")
        assert notes.status_code == 200
        assert notes.json()["historical_applicability"] == "UNVERIFIED"
        assert notes.json()["backtest_eligible"] is False
        assert notes.json()["live_unlocked"] is False
        results = client.get("/api/research/holdout-results")
        assert results.status_code == 200
        assert results.json()["actual_fills_verified"] is False
        assert results.json()["empirical_acceptance"] is False
        assert results.json()["live_unlocked"] is False
        contracts = client.get("/api/research/historical-contracts")
        assert contracts.status_code == 200
        assert contracts.json()["historical_specs_confirmed"] is False
        assert contracts.json()["empirical_acceptance"] is False
        assert contracts.json()["live_unlocked"] is False
        vendor = client.get("/api/research/vendor-imports")
        assert vendor.status_code == 200
        assert vendor.json()["actual_fills_verified"] is False
        assert vendor.json()["empirical_acceptance"] is False
        assert vendor.json()["live_unlocked"] is False
        needed = client.get("/api/research/evidence-needed")
        assert needed.status_code == 200
        assert needed.json()["empirical_acceptance"] is False
        assert needed.json()["backtest_eligible"] is False
        assert needed.json()["live_unlocked"] is False
        summaries = client.get("/api/research/research-summaries")
        assert summaries.status_code == 200
        assert summaries.json()["import"] == "NOT_ATTEMPTED"
        assert summaries.json()["session_schedule"] == "UNVERIFIED"
        assert summaries.json()["backtest_eligible"] is False
        assert summaries.json()["live_unlocked"] is False
        assert all("candles" not in item for item in summaries.json()["files"])
        ticks = client.get("/api/research/tick-diagnostics")
        assert ticks.status_code == 200
        assert ticks.json()["import"] == "NOT_ATTEMPTED"
        assert ticks.json()["session_schedule"] == "UNVERIFIED"
        assert ticks.json()["backtest_eligible"] is False
        assert ticks.json()["live_unlocked"] is False
        intakes = client.get("/api/research/zip-intakes")
        assert intakes.status_code == 200
        assert intakes.json()["research_import_eligible"] is False
        assert intakes.json()["empirical_acceptance"] is False
        assert intakes.json()["live_unlocked"] is False
        exports = client.get("/api/research/broker-exports")
        assert exports.status_code == 200
        assert exports.json()["import"] == "NOT_ATTEMPTED"
        assert exports.json()["backtest_eligible"] is False
        assert exports.json()["live_unlocked"] is False
        assert exports.json()["data_rights"] == "UNVERIFIED"
        quality = client.get("/api/research/fill-quality")
        assert quality.status_code == 200
        body_quality = quality.json()
        assert body_quality["reconciliation"] == "UNVERIFIED"
        assert body_quality["execution_eligible"] is False
        assert body_quality["live_unlocked"] is False
        ledger = client.get("/api/research/intent-ledger")
        assert ledger.status_code == 200
        assert ledger.json()["live_unlocked"] is False
        assert ledger.json()["dispatch"] == "NOT_ATTEMPTED"
        stack = client.get("/api/research/external-stack")
        assert stack.status_code == 200
        assert stack.json()["live_unlocked"] is False
        assert stack.json()["execution_eligible"] is False
        assert stack.json()["libraries"]["alpaca"]["orders"] == "REFUSED"
        operator = client.get("/api/research/operator-readiness")
        assert operator.status_code == 200
        assert operator.json()["status"] == "OPERATOR_READINESS"
        assert operator.json()["live_unlocked"] is False
        assert operator.json()["empirical_acceptance"] is False
        assert operator.json()["session"]["sender_started"] is False
        assert operator.json()["session"]["observation_current"] is False
        preflight = client.get("/api/research/observation-preflight")
        assert preflight.status_code == 200
        assert preflight.json()["sender_started"] is False
        assert preflight.json()["observation_current"] is False
        session = client.get("/api/research/observation-session")
        assert session.status_code == 200
        assert session.json()["observation_current"] is False
        quality = client.get("/api/research/market-data-quality")
        assert quality.status_code == 200
        assert quality.json()["mid_price_substitution"] == "FORBIDDEN"
        assert quality.json()["empirical_acceptance"] is False
        plan = client.get("/api/research/holdout-plan")
        assert plan.status_code == 200
        assert plan.json()["status"] == "NO_VALID_HOLDOUT"
        assert plan.json()["empirical_acceptance"] is False
        studies = client.get("/api/research/model-studies")
        assert studies.status_code == 200
        assert studies.json()["execution_eligible"] is False
        assert studies.json()["inference_eligible"] is False
        assert studies.json()["live_unlocked"] is False
        questions = client.get("/api/research/socratic-gate")
        assert questions.status_code == 200
        assert questions.json()["execution_eligible"] is False
        review = client.post(
            "/api/research/socratic-gate/reviews",
            json={
                "command_id": "00000000-0000-4000-8000-000000000001",
                "answers": {
                    "thesis": "London open failed a prior session high on the bid",
                    "invalidation": "A close back above that high on the next M5 bar",
                    "max_loss": "12.50 in account currency if the stop is hit",
                    "calendar": "missing",
                    "mode": "live locked",
                },
            },
        )
        assert review.status_code == 200
        assert review.json()["status"] == "PASSED"
        assert review.json()["execution_eligible"] is False
        assert review.json()["live_unlocked"] is False
        assert client.get("/api/research/live-readiness").json()["status"] == "LIVE_LOCKED"
        assert client.post("/api/research/live-readiness", json={}).status_code == 405
