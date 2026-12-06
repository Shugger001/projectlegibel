"""Dedicated Tailscale-only telemetry service. Never exposes the main API."""

import argparse
import ipaddress
import logging
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request

from services.mt5_bridge.inventory import accept_inventory
from services.mt5_bridge.review_log import record_review
from services.mt5_bridge.transport import Pairing, accept


def create_receiver(pairing: Pairing, journal: Path, expected_peer: str) -> FastAPI:
    if ipaddress.ip_address(expected_peer) not in ipaddress.ip_network("100.64.0.0/10"):
        raise ValueError("Expected Tailscale IPv4 peer required")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def save_review() -> None:
        try:
            record_review(journal.parent, pairing, datetime.now(UTC))
        except Exception:
            logging.getLogger("uvicorn.error").warning("review_journal_unavailable")

    @app.post("/telemetry")
    async def telemetry(request: Request) -> dict[str, bool]:
        if request.client is None or request.client.host != expected_peer:
            logging.getLogger("uvicorn.error").warning("telemetry_rejected: unexpected_peer")
            raise HTTPException(403, "Unexpected peer")
        raw = bytearray()
        async for part in request.stream():
            raw.extend(part)
            if len(raw) > 1024 * 1024:
                raise HTTPException(413, "Report too large")
        try:
            accept(bytes(raw), pairing, journal, datetime.now(UTC))
        except Exception as exc:
            reasons = {
                "Report authentication rejected": "authentication",
                "Report bridge identity rejected": "bridge_identity",
                "Report clock or freshness rejected": "clock_or_freshness",
                "Unexpected demo account": "account_identity",
                "Observation capture stale at send": "capture_freshness",
                "Broker quote stale or future at receipt": "quote_freshness_at_receipt",
                "Out of order report rejected": "ordering",
                "Replay rejected": "replay",
                "Journal capacity requires operator review": "journal_capacity",
            }
            reason = (
                reasons.get(str(exc), "invalid_report")
                if type(exc) is ValueError
                else "invalid_report"
            )
            logging.getLogger("uvicorn.error").warning("telemetry_rejected: %s", reason)
            raise HTTPException(
                400, "Report rejected", headers={"X-Legibel-Rejection": reason}
            ) from None
        save_review()
        return {"accepted": True, "execution_eligible": False}

    @app.post("/inventory")
    async def inventory(request: Request) -> dict[str, bool]:
        if request.client is None or request.client.host != expected_peer:
            raise HTTPException(403, "Unexpected peer")
        raw = bytearray()
        async for part in request.stream():
            raw.extend(part)
            if len(raw) > 1024 * 1024:
                raise HTTPException(413, "Inventory too large")
        try:
            accept_inventory(
                bytes(raw), pairing, journal.with_name("inventory.sqlite"), datetime.now(UTC)
            )
        except Exception:
            logging.getLogger("uvicorn.error").warning("inventory_rejected")
            raise HTTPException(400, "Inventory rejected") from None
        save_review()
        return {"accepted": True, "execution_eligible": False}

    return app


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairing", type=Path, required=True)
    parser.add_argument("--journal", type=Path, required=True)
    parser.add_argument("--peer", required=True)
    args = parser.parse_args()
    pairing = Pairing.model_validate_json(args.pairing.read_bytes())
    uvicorn.run(
        create_receiver(pairing, args.journal, args.peer),
        host=str(urlsplit(pairing.endpoint).hostname),
        port=8787,
        access_log=False,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
