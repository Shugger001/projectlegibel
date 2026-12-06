from email.message import Message
from urllib.error import HTTPError

from fastapi.testclient import TestClient

from services.mt5_bridge.receiver import create_receiver
from tests.unit.test_bridge_transport import pairing
from windows.mt5_execution_bridge.send import receiver_rejection


def test_only_fixed_receiver_codes_are_printed():
    for value, expected in [
        ("quote_freshness_at_receipt", "quote_freshness_at_receipt"),
        ("secret-or-untrusted-body", "unspecified"),
        ("", "unspecified"),
    ]:
        headers = Message()
        headers["X-Legibel-Rejection"] = value
        error = HTTPError("http://100.64.0.1:8787/telemetry", 400, "rejected", headers, None)
        assert receiver_rejection(error) == expected


def test_invalid_packet_has_safe_reason_without_input_echo(tmp_path):
    with TestClient(
        create_receiver(pairing(), tmp_path / "journal.sqlite", "100.64.0.2"),
        client=("100.64.0.2", 5000),
    ) as client:
        response = client.post("/telemetry", content=b"private-invalid-content")
    assert response.status_code == 400
    assert response.headers["X-Legibel-Rejection"] == "invalid_report"
    assert response.json() == {"detail": "Report rejected"}
    assert "private-invalid" not in response.text
