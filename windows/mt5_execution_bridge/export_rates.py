"""Raw historical M15 export for review. No licensing, backtest or execution approval."""

import argparse
import csv
import hashlib
import io
import json
import os
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from numbers import Integral, Real
from pathlib import Path
from typing import Any, Protocol, cast
from zipfile import ZIP_DEFLATED, ZipFile

from packages.shared_schemas.historical_export import Bar, RawExport, Series
from services.mt5_bridge.research_exports import scope, sign_manifest
from services.mt5_bridge.transport import Pairing
from windows.mt5_execution_bridge.reader import (
    ProbeProfile,
    TerminalAPI,
    load_terminal,
    quote_price,
)


class ExportError(RuntimeError):
    pass


class HistoryAPI(TerminalAPI, Protocol):
    TIMEFRAME_M15: int

    def copy_rates_range(
        self, symbol: str, timeframe: int, start: datetime, end: datetime
    ) -> Any: ...


def integer(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral):
        raise ExportError("INVALID_INTEGER_SOURCE_FIELD")
    return int(value)


def collect(
    api: HistoryAPI,
    profile: ProbeProfile,
    days: int = 30,
    *,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> RawExport:
    if type(days) is not int or not 1 <= days <= 30:
        raise ExportError("EXPORT_RANGE_LIMIT")
    started = clock()
    if started.utcoffset() is None:
        raise ExportError("AWARE_CLOCK_REQUIRED")
    started = started.astimezone(UTC)
    end = datetime.fromtimestamp((int(started.timestamp()) // 900) * 900, UTC)
    start = end - timedelta(days=days)
    try:
        if api.initialize(profile.terminal_path, timeout=profile.timeout_ms) is not True:
            raise ExportError("TERMINAL_INITIALIZATION_FAILED")

        def identity() -> None:
            account = api.account_info()
            if (
                account is None
                or (account.login, account.server, account.company)
                != (profile.expected_login, profile.expected_server, profile.expected_company)
                or account.trade_mode != api.ACCOUNT_TRADE_MODE_DEMO
            ):
                raise ExportError("DEMO_IDENTITY_UNAVAILABLE")

        identity()
        series = []
        for symbol in profile.symbols:
            spec = api.symbol_info(symbol)
            if spec is None or spec.name != symbol or spec.select is not True:
                raise ExportError("EXACT_BROKER_SYMBOL_UNAVAILABLE")
            raw = api.copy_rates_range(symbol, api.TIMEFRAME_M15, start, end - timedelta(seconds=1))
            if raw is None or not 0 < len(raw) <= 3000:
                raise ExportError("HISTORY_UNAVAILABLE_EMPTY_OR_OVERSIZED")
            bars = []
            previous = None
            for row in raw:
                opened = datetime.fromtimestamp(integer(row["time"]), UTC)
                if (
                    not start <= opened < end
                    or opened + timedelta(minutes=15) > started
                    or int(opened.timestamp()) % 900
                    or (previous is not None and opened <= previous)
                ):
                    raise ExportError("INVALID_INCOMPLETE_DUPLICATE_OR_UNORDERED_BAR")
                prices = {}
                for field in ("open", "high", "low", "close"):
                    value = row[field]
                    if isinstance(value, bool) or not isinstance(value, Real):
                        raise ExportError("INVALID_NUMERIC_SOURCE_FIELD")
                    prices[field] = quote_price(float(value), spec.digits, spec.point)
                bars.append(
                    Bar(
                        opened_at=opened,
                        **prices,
                        tick_volume=integer(row["tick_volume"]),
                        spread_points=integer(row["spread"]),
                        real_volume=integer(row["real_volume"]),
                    )
                )
                previous = opened
            series.append(
                Series(
                    symbol=symbol,
                    digits=spec.digits,
                    point=Decimal(str(spec.point)),
                    bars=tuple(bars),
                )
            )
        identity()
        terminal = api.terminal_info()
        captured = clock()
        if (
            captured.utcoffset() is None
            or captured < started
            or captured - started > timedelta(seconds=30)
            or terminal is None
            or terminal.connected is not True
        ):
            raise ExportError("EXPORT_CLOCK_DURATION_OR_CONNECTION_INVALID")
        return RawExport(
            requested_start=start,
            requested_end_exclusive=end,
            retrieved_at=captured.astimezone(UTC),
            broker_company=profile.expected_company,
            broker_server=profile.expected_server,
            sdk_version=api.__version__,
            terminal_build=terminal.build,
            series=tuple(series),
        )
    finally:
        api.shutdown()


def publish(export: RawExport, output: Path, pairing: Pairing) -> dict[str, Any]:
    if output.exists():
        raise FileExistsError("Export already exists")
    output.parent.mkdir(parents=True, exist_ok=True)
    files: dict[str, bytes] = {}
    descriptions = []
    for index, series in enumerate(export.series, 1):
        name = f"series-{index:02d}.csv"
        text = io.StringIO(newline="")
        writer = csv.writer(text, lineterminator="\n")
        writer.writerow(
            [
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
            ]
        )
        for bar in series.bars:
            writer.writerow(
                [
                    bar.opened_at.isoformat(),
                    export.model_dump(mode="json")["retrieved_at"],
                    "true",
                    *(
                        format(getattr(bar, field), "f")
                        for field in ("open", "high", "low", "close")
                    ),
                    bar.tick_volume,
                    bar.spread_points,
                    bar.real_volume,
                ]
            )
        data = text.getvalue().encode()
        files[name] = data
        gaps = sum(
            1
            for left, right in zip(series.bars, series.bars[1:])
            if right.opened_at - left.opened_at != timedelta(minutes=15)
        )
        descriptions.append(
            {
                "file": name,
                "symbol": series.symbol,
                "rows": len(series.bars),
                "first_open": series.bars[0].opened_at.isoformat(),
                "last_open": series.bars[-1].opened_at.isoformat(),
                "observed_gap_count": gaps,
                "current_digits": series.digits,
                "current_point": format(series.point, "f"),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    manifest = {
        **export.model_dump(mode="json", exclude={"series"}),
        "timeframe": "M15",
        "files": descriptions,
        "price_basis": "UNVERIFIED",
        "availability_basis": "CONSERVATIVE_EXPORT_TIME",
        "data_rights": "UNVERIFIED",
        "session_schedule": "UNVERIFIED",
        "coverage_completeness": "UNVERIFIED",
        "historical_contracts_and_costs": "UNVERIFIED",
        "backtest_eligible": False,
        "execution_eligible": False,
        "notes": [
            "No missing bars, bid/ask sides, ticks, sessions or fills are invented.",
            "Bar spread is SDK-reported points, not an execution-cost model.",
            "Current digits/point are export metadata, not certified historical contract specifications.",
            "Raw extra-column CSV is not an accepted Legibel research-import manifest. Review rights, basis, sessions and historical evidence before conversion or use.",
        ],
    }
    if (export.broker_server, export.broker_company) != (
        pairing.expected_server,
        pairing.expected_company,
    ):
        raise ExportError("PAIRING_SCOPE_MISMATCH")
    manifest.update(
        bridge_id=pairing.bridge_id,
        expected_demo_scope=scope(pairing),
        signature_scheme="HMAC_SHA256_RESEARCH_V1",
    )
    manifest["signature"] = sign_manifest(manifest, pairing)
    files["manifest.json"] = json.dumps(manifest, indent=2).encode()
    files["SHA256SUMS.txt"] = "".join(
        hashlib.sha256(data).hexdigest() + "  " + name + "\n" for name, data in files.items()
    ).encode()
    with tempfile.NamedTemporaryFile(
        prefix=".legibel-export-", suffix=".part", dir=output.parent, delete=False
    ) as handle:
        temporary = Path(handle.name)
    try:
        with ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        if temporary.stat().st_size > 50 * 1024 * 1024:
            raise ExportError("EXPORT_SIZE_LIMIT")
        with temporary.open("r+b") as handle:
            os.fsync(handle.fileno())
        # Exclusive publication: no existing artifact is replaced, even in a race.
        os.link(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    return {
        "status": "UNVERIFIED_RESEARCH_EXPORT_SAVED",
        "output": str(output),
        "series": len(export.series),
        "rows": sum(len(s.bars) for s in export.series),
        "backtest_eligible": False,
        "execution_eligible": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pairing", type=Path, required=True)
    parser.add_argument("--days", type=int, default=30, choices=range(1, 31))
    args = parser.parse_args()
    try:
        api = cast(HistoryAPI, load_terminal())
        if args.profile.stat().st_size > 128 * 1024:
            raise ExportError("PROFILE_SIZE_LIMIT")
        profile = ProbeProfile.model_validate_json(args.profile.read_bytes())
        if args.pairing.stat().st_size > 128 * 1024:
            raise ExportError("PAIRING_SIZE_LIMIT")
        pairing = Pairing.model_validate_json(args.pairing.read_bytes())
        if (profile.expected_login, profile.expected_server, profile.expected_company) != (
            pairing.expected_login,
            pairing.expected_server,
            pairing.expected_company,
        ):
            raise ExportError("PAIRING_SCOPE_MISMATCH")
        if args.output.exists() or not Path(profile.terminal_path).is_file():
            raise ExportError("OUTPUT_EXISTS_OR_TERMINAL_MISSING")
        print(json.dumps(publish(collect(api, profile, args.days), args.output, pairing)))
        return 0
    except Exception as exc:
        code = str(exc) if type(exc) is ExportError else "INVALID_SOURCE_OR_EXPORT_UNAVAILABLE"
        print(f"Historical export unavailable: {code}. No successful export claimed.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
