"""Authenticated raw export review; no database import or rights attestation."""

import csv
import hashlib
import hmac
import io
import json
import re
from datetime import timedelta
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from packages.shared_schemas.historical_export import Bar, RawExport, Series
from services.mt5_bridge.transport import Pairing


def scope(pairing: Pairing) -> str:
    return hmac.new(
        pairing.secret.get_secret_value().encode(),
        f"LEGIBEL_RESEARCH_SCOPE_V1|{pairing.expected_login}|{pairing.expected_server}|{pairing.expected_company}".encode(),
        hashlib.sha256,
    ).hexdigest()


def sign_manifest(manifest: dict[str, Any], pairing: Pairing) -> str:
    body = {key: value for key, value in manifest.items() if key != "signature"}
    return hmac.new(
        pairing.secret.get_secret_value().encode(),
        b"LEGIBEL_RESEARCH_EXPORT_V1\n"
        + json.dumps(body, sort_keys=True, separators=(",", ":")).encode(),
        hashlib.sha256,
    ).hexdigest()


def inspect_export(path: Path, pairing: Pairing) -> dict[str, Any]:
    if path.stat().st_size > 50 * 1024 * 1024:
        raise ValueError("Export size limit")
    with ZipFile(path) as archive:
        entries = archive.infolist()
        names = [item.filename for item in entries]
        if (
            len(entries) > 22
            or len(set(names)) != len(names)
            or sum(item.file_size for item in entries) > 50 * 1024 * 1024
        ):
            raise ValueError("Invalid bounded export archive")
        info = archive.getinfo("manifest.json")
        if info.file_size > 256 * 1024:
            raise ValueError("Manifest size limit")
        manifest = json.loads(archive.read(info))
        if (
            not isinstance(manifest, dict)
            or not isinstance(manifest.get("signature"), str)
            or not hmac.compare_digest(manifest["signature"], sign_manifest(manifest, pairing))
            or manifest.get("bridge_id") != pairing.bridge_id
            or manifest.get("expected_demo_scope") != scope(pairing)
            or manifest.get("signature_scheme") != "HMAC_SHA256_RESEARCH_V1"
        ):
            raise ValueError("Research export authentication failed")
        if (
            manifest.get("backtest_eligible") is not False
            or manifest.get("execution_eligible") is not False
            or manifest.get("data_rights") != "UNVERIFIED"
            or manifest.get("availability_basis") != "CONSERVATIVE_EXPORT_TIME"
            or manifest.get("price_basis") != "UNVERIFIED"
            or manifest.get("timeframe") != "M15"
            or any(
                manifest.get(k) != "UNVERIFIED"
                for k in (
                    "session_schedule",
                    "coverage_completeness",
                    "historical_contracts_and_costs",
                )
            )
        ):
            raise ValueError("Raw export cannot grant rights or execution approval")
        descriptions = manifest.get("files")
        if not isinstance(descriptions, list) or not 1 <= len(descriptions) <= 20:
            raise ValueError("Invalid series manifest")
        expected = ["manifest.json", "SHA256SUMS.txt"] + [d["file"] for d in descriptions]
        if (
            len(set(expected)) != len(expected)
            or set(names) != set(expected)
            or any(not re.fullmatch(r"series-\d{2}\.csv", d["file"]) for d in descriptions)
        ):
            raise ValueError("Unexpected archive paths")
        series = []
        for desc in descriptions:
            data = archive.read(desc["file"])
            if hashlib.sha256(data).hexdigest() != desc["sha256"]:
                raise ValueError("CSV integrity failed")
            reader = csv.reader(io.StringIO(data.decode("utf-8"), newline=""))
            if next(reader) != [
                "opened_at",
                "available_at",
                "completed",
                "open",
                "high",
                "low",
                "close",
                "tick_volume",
                "spread_points",
                "real_volume",
            ]:
                raise ValueError("Unexpected source CSV header")
            bars = []
            for row in reader:
                if (
                    len(row) != 10
                    or row[1] != manifest["retrieved_at"]
                    or row[2] != "true"
                    or not all(re.fullmatch(r"\d{1,20}", v) for v in row[7:])
                ):
                    raise ValueError("Invalid raw source row")
                bars.append(
                    Bar.model_validate(
                        dict(
                            opened_at=row[0],
                            open=row[3],
                            high=row[4],
                            low=row[5],
                            close=row[6],
                            tick_volume=int(row[7]),
                            spread_points=int(row[8]),
                            real_volume=int(row[9]),
                        )
                    )
                )
                if len(bars) > 3000:
                    raise ValueError("Series row limit")
            item = Series(
                symbol=desc["symbol"],
                digits=desc["current_digits"],
                point=desc["current_point"],
                bars=tuple(bars),
            )
            gaps = sum(
                1
                for left, right in zip(bars, bars[1:])
                if right.opened_at - left.opened_at != timedelta(minutes=15)
            )
            if (
                len(bars) != desc["rows"]
                or bars[0].opened_at.isoformat() != desc["first_open"]
                or bars[-1].opened_at.isoformat() != desc["last_open"]
                or gaps != desc["observed_gap_count"]
            ):
                raise ValueError("Series coverage metadata mismatch")
            series.append(item)
        export = RawExport.model_validate(
            {
                **{key: manifest[key] for key in RawExport.model_fields if key != "series"},
                "series": series,
            }
        )
        if (
            (export.broker_server, export.broker_company)
            != (pairing.expected_server, pairing.expected_company)
            or not timedelta(0)
            < export.requested_end_exclusive - export.requested_start
            <= timedelta(days=30)
            or export.requested_end_exclusive > export.retrieved_at
        ):
            raise ValueError("Export identity or period mismatch")
        for item in series:
            previous = None
            for bar in item.bars:
                if (
                    not export.requested_start <= bar.opened_at < export.requested_end_exclusive
                    or bar.opened_at + timedelta(minutes=15) > export.retrieved_at
                    or int(bar.opened_at.timestamp()) % 900
                    or (previous is not None and bar.opened_at <= previous)
                ):
                    raise ValueError("Unclosed, unordered or out-of-range historical bar")
                previous = bar.opened_at
        # Check the auxiliary file hashes as well; it does not self-certify origin.
        sums = archive.read("SHA256SUMS.txt").decode()
        expected_sums = "".join(
            hashlib.sha256(archive.read(name)).hexdigest() + "  " + name + "\n"
            for name in names
            if name != "SHA256SUMS.txt"
        )
        if sums != expected_sums:
            raise ValueError("Export hash manifest mismatch")
    return {
        "status": "AUTHENTICATED_RAW_EXPORT_REVIEWED",
        "symbols": [s.symbol for s in series],
        "rows": sum(len(s.bars) for s in series),
        "retrieved_at": export.retrieved_at.isoformat(),
        "data_rights": "UNVERIFIED",
        "coverage_completeness": "UNVERIFIED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
    }


def public_exports(folder: Path, pairing_path: Path) -> dict[str, Any]:
    locked = {
        "import": "NOT_ATTEMPTED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
        "dispatch": "NOT_ATTEMPTED",
        "data_rights": "UNVERIFIED",
        "note": "Authenticated raw export review is not licensed rights, import, or a backtest.",
    }
    if not pairing_path.is_file():
        return {**locked, "status": "PAIRING_UNAVAILABLE", "file_count": 0, "files": []}
    try:
        pairing = Pairing.model_validate_json(pairing_path.read_bytes())
    except Exception:
        return {**locked, "status": "PAIRING_UNAVAILABLE", "file_count": 0, "files": []}
    files: list[dict[str, Any]] = []
    if folder.is_dir():
        zips = [
            path for path in sorted(folder.iterdir()) if path.is_file() and path.suffix == ".zip"
        ]
        for path in zips[:20]:
            try:
                reviewed = inspect_export(path, pairing)
                files.append(
                    {
                        "name": path.name,
                        "status": reviewed["status"],
                        "symbol_count": len(reviewed["symbols"]),
                        "rows": reviewed["rows"],
                        "data_rights": "UNVERIFIED",
                        "research_import_eligible": False,
                        "backtest_eligible": False,
                        "execution_eligible": False,
                    }
                )
            except Exception:
                files.append(
                    {
                        "name": path.name,
                        "status": "EXPORT_REVIEW_FAILED",
                        "symbol_count": 0,
                        "rows": 0,
                        "data_rights": "UNVERIFIED",
                        "research_import_eligible": False,
                        "backtest_eligible": False,
                        "execution_eligible": False,
                    }
                )
    if not files:
        status = "NO_STORED_EXPORT"
    elif all(item["status"] == "AUTHENTICATED_RAW_EXPORT_REVIEWED" for item in files):
        status = "AUTHENTICATED_RAW_EXPORT_REVIEWED"
    else:
        status = "EXPORT_REVIEW_FAILED"
    return {**locked, "status": status, "file_count": len(files), "files": files}
