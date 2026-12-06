"""Send authenticated read-only telemetry exclusively through Tailscale."""

import argparse
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal, cast
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4

from services.mt5_bridge.transport import Pairing, Report, digest
from windows.mt5_execution_bridge.diagnostics import reason
from windows.mt5_execution_bridge.inventory import InventoryAPI, deliver
from windows.mt5_execution_bridge.reader import (
    ProbeProfile,
    StaleBrokerQuote,
    load_terminal,
    observe,
)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


REJECTION_CODES = frozenset(
    {
        "authentication",
        "bridge_identity",
        "clock_or_freshness",
        "account_identity",
        "capture_freshness",
        "quote_freshness_at_receipt",
        "ordering",
        "replay",
        "journal_capacity",
        "invalid_report",
    }
)


def receiver_rejection(error: HTTPError) -> str:
    """Print only known fixed codes; never echo arbitrary response bodies or headers."""
    value = error.headers.get("X-Legibel-Rejection", "") if error.headers else ""
    return value if value in REJECTION_CODES else "unspecified"


def remaining_delay(started: float, finished: float, delivered: bool) -> float:
    """One-second start-to-start sampling, with backoff after delivery failures."""
    return max(0.05, (1.0 if delivered else 5.0) - max(0.0, finished - started))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--pairing", type=Path, required=True)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    api = load_terminal()
    profile = ProbeProfile.model_validate_json(args.profile.read_bytes())
    pairing = Pairing.model_validate_json(args.pairing.read_bytes())
    if (profile.expected_login, profile.expected_server, profile.expected_company) != (
        pairing.expected_login,
        pairing.expected_server,
        pairing.expected_company,
    ):
        raise ValueError("Pairing and profile account identities differ")
    opener = build_opener(ProxyHandler({}), NoRedirect())
    next_inventory = 0.0
    while True:
        if time.monotonic() >= next_inventory:
            try:
                deliver(cast(InventoryAPI, api), profile, pairing, opener)
                print(
                    "Inventory evidence delivered; reconciliation remains UNVERIFIED; trading locked.",
                    flush=True,
                )
            except Exception:
                print(
                    "Inventory evidence unavailable; reconciliation remains UNVERIFIED; trading locked.",
                    flush=True,
                )
            next_inventory = time.monotonic() + 30
        started = time.monotonic()
        delivered = False
        observation = None
        detail = "NONE"
        state: Literal["FRESH_OBSERVATION", "STALE_BROKER_QUOTES", "UNAVAILABLE"] = "UNAVAILABLE"
        try:
            observation = observe(api, profile)
            state = "FRESH_OBSERVATION"
        except StaleBrokerQuote as exc:
            state = "STALE_BROKER_QUOTES"
            detail = reason(exc)
        except Exception as exc:
            detail = reason(exc)
        now = datetime.now(UTC)
        report = Report(
            bridge_id=pairing.bridge_id,
            message_id=uuid4(),
            sent_at=now,
            expires_at=now + timedelta(seconds=10),
            state=state,
            observation=observation,
            signature="0" * 64,
        )
        report = report.model_copy(update={"signature": digest(report, pairing)})
        try:
            request = Request(
                pairing.endpoint,
                data=report.model_dump_json().encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(request, timeout=5) as response:
                if (
                    response.status != 200
                    or response.read(1024) != b'{"accepted":true,"execution_eligible":false}'
                ):
                    raise ValueError("Receiver did not acknowledge telemetry")
            delivered = True
            print(f"Delivered: {state}; reason={detail}; trading remains locked.", flush=True)
        except HTTPError as exc:
            print(
                f"Delivery rejected: HTTP {exc.code}; observation={state}; reason={detail}; receiver_reason={receiver_rejection(exc)}; trading remains locked.",
                flush=True,
            )
        except (URLError, TimeoutError, OSError):
            print(
                f"Delivery connection unavailable; observation={state}; reason={detail}; trading remains locked.",
                flush=True,
            )
        except Exception:
            print(
                f"Delivery acknowledgement invalid; observation={state}; reason={detail}; trading remains locked.",
                flush=True,
            )
        if args.once:
            break
        time.sleep(remaining_delay(started, time.monotonic(), delivered))


if __name__ == "__main__":
    main()
