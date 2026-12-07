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
        assert client.post("/api/research/live-readiness", json={}).status_code == 405
