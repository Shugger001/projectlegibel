"""Immutable observed flat-account starting point, not historical reconciliation proof."""

import argparse
import hashlib
import hmac
import json
import os
import sqlite3
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import Field

from services.market_data.schemas import StrictModel, UTCStamp
from services.mt5_bridge.cashflow import review
from services.mt5_bridge.history_coverage import CombinedInventory, CoverageError, resolve
from services.mt5_bridge.inventory import Inventory, InventoryReport, signature
from services.mt5_bridge.transport import Pairing, Report, digest
from services.risk_engine.schemas import Money


class Baseline(StrictModel):
    baseline_id: UUID
    kind: Literal["OBSERVED_FLAT_START"] = "OBSERVED_FLAT_START"
    login: int = Field(gt=0)
    server: str
    company: str
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    balance: Money
    equity: Money
    baseline_at: UTCStamp
    telemetry_message_id: UUID
    inventory_message_id: UUID
    telemetry_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    inventory_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reconciliation: Literal["UNVERIFIED"] = "UNVERIFIED"
    execution_eligible: Literal[False] = False


def sources(
    telemetry: Path, inventory: Path, pairing: Pairing, now: datetime
) -> tuple[Report, InventoryReport]:
    if now.utcoffset() is None:
        raise ValueError("Aware clock required")
    with sqlite3.connect(f"file:{telemetry}?mode=ro", uri=True, timeout=2) as db:
        row = db.execute("SELECT body FROM latest_report WHERE slot=1").fetchone()
    with sqlite3.connect(f"file:{inventory}?mode=ro", uri=True, timeout=2) as db:
        other = db.execute("SELECT body FROM latest WHERE slot=1").fetchone()
    if not row or not other:
        raise ValueError("Current evidence required")
    report = Report.model_validate_json(row[0])
    evidence = InventoryReport.model_validate_json(other[0])
    if (
        not hmac.compare_digest(report.signature, digest(report, pairing))
        or not hmac.compare_digest(evidence.signature, signature(evidence, pairing))
        or report.bridge_id != pairing.bridge_id
        or evidence.bridge_id != pairing.bridge_id
    ):
        raise ValueError("Source authentication failed")
    if (
        not report.sent_at <= now < report.expires_at
        or not evidence.sent_at <= now <= evidence.sent_at + timedelta(seconds=45)
        or report.observation is None
    ):
        raise ValueError("Fresh source evidence required")
    obs = report.observation
    inv = evidence.payload
    expected = (pairing.expected_login, pairing.expected_server, pairing.expected_company)
    if (obs.account.login, obs.account.server, obs.account.company) != expected or (
        inv.login,
        inv.server,
        inv.company,
    ) != expected:
        raise ValueError("Source account identity mismatch")
    if not now - timedelta(
        seconds=2
    ) <= obs.account.observed_at <= obs.captured_at <= report.sent_at or any(
        not now - timedelta(seconds=2) <= q.observed_at <= now for q in obs.quotes
    ):
        raise ValueError("Current account and quotes required")
    return report, evidence


def pin(
    pairing: Pairing, telemetry: Path, inventory: Path, output: Path, now: datetime
) -> Baseline:
    if output.exists():
        raise FileExistsError("Baseline already exists; never overwrite or reset it automatically")
    report, evidence = sources(telemetry, inventory, pairing, now)
    obs = report.observation
    assert obs is not None
    inv = evidence.payload
    if (
        abs((obs.captured_at - inv.captured_at).total_seconds()) > 2
        or obs.positions
        or inv.positions
        or inv.active_orders
        or inv.history_orders
        or inv.deals
    ):
        raise ValueError("Pin requires close-in-time flat and quiet broker evidence")
    baseline = Baseline(
        baseline_id=uuid4(),
        login=obs.account.login,
        server=obs.account.server,
        company=obs.account.company,
        currency=obs.account.currency,
        balance=obs.account.balance,
        equity=obs.account.equity,
        baseline_at=obs.captured_at,
        telemetry_message_id=report.message_id,
        inventory_message_id=evidence.message_id,
        telemetry_sha256=hashlib.sha256(report.model_dump_json().encode()).hexdigest(),
        inventory_sha256=hashlib.sha256(evidence.model_dump_json().encode()).hexdigest(),
    )
    # Store full authenticated source evidence, not just mutable references to latest rows.
    body = json.dumps(
        {
            "baseline": baseline.model_dump(mode="json"),
            "telemetry": report.model_dump(mode="json"),
            "inventory": evidence.model_dump(mode="json"),
        }
    ).encode()
    output.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as handle:
        handle.write(body)
        handle.flush()
        os.fsync(handle.fileno())
    return baseline


def read_baseline(output: Path, pairing: Pairing) -> Baseline:
    if output.stat().st_size > 2 * 1024 * 1024:
        raise ValueError("Baseline file oversized")
    raw = json.loads(output.read_bytes())
    baseline = Baseline.model_validate(raw["baseline"])
    report = Report.model_validate(raw["telemetry"])
    evidence = InventoryReport.model_validate(raw["inventory"])
    obs = report.observation
    inv = evidence.payload
    if (
        obs is None
        or not hmac.compare_digest(report.signature, digest(report, pairing))
        or not hmac.compare_digest(evidence.signature, signature(evidence, pairing))
        or hashlib.sha256(report.model_dump_json().encode()).hexdigest()
        != baseline.telemetry_sha256
        or hashlib.sha256(evidence.model_dump_json().encode()).hexdigest()
        != baseline.inventory_sha256
    ):
        raise ValueError("Baseline source integrity failed")
    if (
        (baseline.login, baseline.server, baseline.company)
        != (pairing.expected_login, pairing.expected_server, pairing.expected_company)
        or (obs.account.login, obs.account.server, obs.account.company)
        != (baseline.login, baseline.server, baseline.company)
        or (inv.login, inv.server, inv.company)
        != (baseline.login, baseline.server, baseline.company)
        or report.bridge_id != pairing.bridge_id
        or evidence.bridge_id != pairing.bridge_id
        or baseline.baseline_at != obs.captured_at
        or baseline.balance != obs.account.balance
        or baseline.equity != obs.account.equity
        or baseline.currency != obs.account.currency
        or baseline.telemetry_message_id != report.message_id
        or baseline.inventory_message_id != evidence.message_id
        or obs.positions
        or inv.positions
        or inv.active_orders
        or inv.history_orders
        or inv.deals
        or abs((obs.captured_at - inv.captured_at).total_seconds()) > 2
    ):
        raise ValueError("Baseline does not match stored flat-account evidence")
    return baseline


def comparison(
    baseline: Baseline,
    report: Report,
    evidence: InventoryReport,
    now: datetime,
    *,
    archive: Path | None = None,
    pairing: Pairing | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "state": "EVIDENCE_UNAVAILABLE",
        "checked_at": now.isoformat(),
        "valid_until": None,
        "baseline_at": baseline.baseline_at.isoformat(),
        "currency": baseline.currency,
        "starting_balance": format(baseline.balance, "f"),
        "cashflow": None,
        "coverage": None,
        "reconciliation": "UNVERIFIED",
        "execution_eligible": False,
    }
    obs = report.observation
    assert obs is not None
    inv = evidence.payload
    result["valid_until"] = min(
        report.expires_at,
        evidence.sent_at + timedelta(seconds=45),
        obs.account.observed_at + timedelta(seconds=2),
        *(q.observed_at + timedelta(seconds=2) for q in obs.quotes),
    ).isoformat()
    if obs.captured_at < baseline.baseline_at or inv.window_end <= baseline.baseline_at:
        result["state"] = "AWAITING_POST_BASELINE_EVIDENCE"
    elif obs.account.currency != baseline.currency:
        result["state"] = "ACCOUNT_CURRENCY_CHANGED"
    else:
        available: Inventory | CombinedInventory = inv
        if inv.window_start > baseline.baseline_at or (
            archive is not None and (archive / "reviews.sqlite").exists()
        ):
            if archive is None or pairing is None:
                result["state"] = "COVERAGE_GAP"
                return result
            try:
                available, result["coverage"] = resolve(
                    archive, pairing, baseline.baseline_id, baseline.baseline_at, inv
                )
            except CoverageError as exc:
                result["state"] = exc.code
                return result
        else:
            result["coverage"] = {
                "state": "CURRENT_WINDOW",
                "from": baseline.baseline_at.isoformat(),
                "through": inv.window_end.isoformat(),
                "archived_windows": 0,
                "archive_head": None,
            }
        result.update(review(baseline.balance, baseline.baseline_at, obs, available))
    return result


def baseline_status(
    pairing_path: Path, telemetry: Path, inventory: Path, output: Path, now: datetime
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "state": "BASELINE_MISSING",
        "checked_at": now.isoformat(),
        "valid_until": None,
        "baseline_at": None,
        "currency": None,
        "starting_balance": None,
        "cashflow": None,
        "coverage": None,
        "reconciliation": "UNVERIFIED",
        "execution_eligible": False,
    }
    if not output.exists():
        return result
    try:
        pairing = Pairing.model_validate_json(pairing_path.read_bytes())
        baseline = read_baseline(output, pairing)
        result.update(
            state="EVIDENCE_UNAVAILABLE",
            baseline_at=baseline.baseline_at.isoformat(),
            currency=baseline.currency,
            starting_balance=format(baseline.balance, "f"),
        )
        report, evidence = sources(telemetry, inventory, pairing, now)
        return comparison(baseline, report, evidence, now, archive=output.parent, pairing=pairing)
    except Exception:
        if result["baseline_at"] is None:
            result["state"] = "BASELINE_INVALID"
        return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path(".local/bridge"))
    parser.add_argument("--wait-seconds", type=int, default=0, choices=range(0, 61))
    args = parser.parse_args()
    folder = args.directory
    pairing = Pairing.model_validate_json((folder / "pairing.json").read_bytes())
    deadline = time.monotonic() + args.wait_seconds
    while True:
        try:
            value = pin(
                pairing,
                folder / "telemetry.sqlite",
                folder / "inventory.sqlite",
                folder / "baseline.json",
                datetime.now(UTC),
            )
            print(
                json.dumps(
                    {
                        "state": "OBSERVED_FLAT_START_SAVED",
                        "baseline_at": value.baseline_at.isoformat(),
                        "reconciliation": "UNVERIFIED",
                        "execution_eligible": False,
                    }
                )
            )
            return
        except FileExistsError:
            raise SystemExit("Baseline already exists; no reset performed") from None
        except Exception:
            if time.monotonic() >= deadline:
                raise SystemExit(
                    "Fresh flat-account evidence not available; no baseline created"
                ) from None
            time.sleep(1)


if __name__ == "__main__":
    main()
