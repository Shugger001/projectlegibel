from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from services.market_data.providers import MAX_FILE_BYTES, CSVProvider
from services.market_data.schemas import Manifest, Tick
from services.market_data.store import load_manifest
from services.market_data.validation import quote_restrictions, validate
from tests.interpreter import PYTHON
from tests.market_helpers import NOW, START, candles, csv_bytes, manifest, ticks


def codes(raw: bytes, **metadata: object) -> set[str]:
    report, _ = validate(raw, manifest(**metadata), now=NOW)
    assert report.status == "REJECTED" and report.live_eligible is False
    return {issue.code for issue in report.issues}


def test_paired_candles_are_historical_not_live() -> None:
    report, rows = validate(csv_bytes(candles()), manifest(), now=NOW)
    assert report.status == "ACCEPTED" and report.expected_candles == 3
    assert report.row_count == 3 and report.missing_observations == 0
    assert report.execution_price_coverage == "BID_ASK" and report.live_eligible is False
    assert rows[0].bid.open == Decimal("1.1000")


@pytest.mark.parametrize(
    "field,value",
    [
        ("bid_open", "0"),
        ("bid_high", "1.0"),
        ("bid_low", "1.2"),
        ("ask_close", "1.0"),
        ("bid_open", "NaN"),
        ("bid_open", "Infinity"),
        ("bid_open", "1.12345678901"),
        ("opened_at", "2026-11-02T12:00:00"),
        ("available_at", "1793613600"),
        ("available_at", "2026-11-02T13:00:00+01:00"),
        ("completed", "1"),
    ],
)
def test_invalid_rows_are_rejected(field: str, value: str) -> None:
    rows = candles()
    rows[0][field] = value
    assert codes(csv_bytes(rows)) & {"OBSERVATION_INVALID", "COMPLETION_FLAG_INVALID"}


def test_order_and_duplicates_are_not_silently_repaired() -> None:
    rows = candles()
    assert "TIMESTAMPS_NOT_INCREASING" in codes(csv_bytes(list(reversed(rows))))
    assert "DUPLICATE_TIMESTAMP" in codes(csv_bytes([rows[0], rows[0], rows[2]]))


@pytest.mark.parametrize("remove", [0, 1, 2])
def test_missing_boundary_and_internal_candles(remove: int) -> None:
    rows = candles()
    rows.pop(remove)
    assert "MISSING_OBSERVATIONS" in codes(csv_bytes(rows))


def test_incomplete_and_early_availability() -> None:
    rows = candles()
    rows[-1]["completed"] = "false"
    assert "INCOMPLETE_CANDLE" in codes(csv_bytes(rows))
    rows = candles()
    rows[0]["available_at"] = START.isoformat()
    assert "OBSERVATION_INVALID" in codes(csv_bytes(rows))


def test_future_availability_and_export_basis() -> None:
    rows = candles()
    rows[0]["available_at"] = (NOW + timedelta(hours=1)).isoformat()
    assert "AVAILABILITY_IN_FUTURE" in codes(csv_bytes(rows))
    assert "EXPORT_AVAILABILITY_MISMATCH" in codes(
        csv_bytes(candles()), availability_basis="CONSERVATIVE_EXPORT_TIME"
    )
    rows = candles()
    for row in rows:
        row["available_at"] = NOW.isoformat()
    report, _ = validate(
        csv_bytes(rows), manifest(availability_basis="CONSERVATIVE_EXPORT_TIME"), now=NOW
    )
    assert report.status == "ACCEPTED"


def test_spreads_outliers_and_wicks_quarantined() -> None:
    rows = candles()
    for field in ("open", "high", "low", "close"):
        rows[1]["ask_" + field] = "1.3"
    assert "SPREAD_OUTLIER" in codes(csv_bytes(rows))
    rows = candles()
    rows[1]["bid_high"] = "1.3"
    rows[1]["ask_high"] = "1.3002"
    assert "PRICE_OUTLIER" in codes(csv_bytes(rows))


def test_explicit_short_closure_is_not_hidden_inside_candle() -> None:
    assert "OUTSIDE_SESSION" in codes(
        csv_bytes(candles()),
        scheduled_closures=[
            {
                "start": START + timedelta(seconds=15),
                "end": START + timedelta(seconds=20),
                "reason": "TEST_ONLY closure",
            }
        ],
    )


def test_declared_closure_explains_a_gap_without_imputation() -> None:
    rows = candles()
    rows.pop(1)
    report, observations = validate(
        csv_bytes(rows),
        manifest(
            scheduled_closures=[
                {
                    "start": START + timedelta(minutes=1),
                    "end": START + timedelta(minutes=2),
                    "reason": "TEST_ONLY closure",
                }
            ]
        ),
        now=NOW,
    )
    assert report.status == "ACCEPTED" and report.scheduled_closed_intervals == 1
    assert report.expected_candles == 2 and len(observations) == 2


def test_midpoint_and_single_sided_candles_never_gain_execution_prices() -> None:
    for basis in ("MID", "BID", "ASK"):
        rows = [
            {k: v for k, v in row.items() if not k.startswith(("bid_", "ask_"))}
            | {field: row["bid_" + field] for field in ("open", "high", "low", "close")}
            for row in candles()
        ]
        report, observations = validate(csv_bytes(rows), manifest(price_basis=basis), now=NOW)
        assert report.status == "ACCEPTED" and report.execution_price_coverage == "RESEARCH_ONLY"
        assert getattr(observations[0], basis.lower()) is not None


def test_ticks_validate_gaps_and_crossed_quotes() -> None:
    meta = manifest(kind="TICKS", timeframe=None, period_end=START + timedelta(minutes=1))
    report, _ = validate(csv_bytes(ticks()), meta, now=NOW)
    assert report.status == "ACCEPTED"
    rows = ticks()
    rows[1]["ask"] = "1.0"
    report, _ = validate(csv_bytes(rows), meta, now=NOW)
    assert report.status == "REJECTED"
    report, _ = validate(
        csv_bytes(ticks()[::2]),
        meta.model_copy(
            update={"policy": meta.policy.model_copy(update={"max_tick_gap_seconds": 10})}
        ),
        now=NOW,
    )
    assert "TICK_GAP" in {i.code for i in report.issues}


def test_stale_and_future_quotes_block_at_decision_time() -> None:
    quote = Tick.model_validate(ticks()[0])
    assert quote_restrictions(None, decision_at=START, max_age_seconds=5) == ("QUOTE_MISSING",)
    assert quote_restrictions(
        quote, decision_at=START + timedelta(seconds=6), max_age_seconds=5
    ) == ("QUOTE_STALE",)
    assert quote_restrictions(
        quote, decision_at=START - timedelta(seconds=1), max_age_seconds=5
    ) == ("QUOTE_NOT_YET_AVAILABLE",)
    assert (
        quote_restrictions(quote, decision_at=START + timedelta(seconds=5), max_age_seconds=5) == ()
    )


@pytest.mark.parametrize(
    "change",
    [
        dict(rights_confirmed=False),
        dict(source_timezone="Unknown/Zone"),
        dict(base_currency="XAU"),
        dict(quote_currency="EUR"),
        dict(kind="TICKS"),
        dict(timeframe=None),
        dict(period_start="2026-11-02T12:00:00"),
        dict(retrieved_at=123),
        dict(sessions=[]),
    ],
)
def test_bad_manifest_rejected(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        manifest(**change)


def test_headers_encoding_empty_and_size_limits() -> None:
    assert "CSV_HEADERS_INVALID" in codes(
        csv_bytes(candles()).replace(b"available_at", b"opened_at", 1)
    )
    assert "CSV_MISSING_OR_EXTRA_VALUES" in codes(csv_bytes(candles()).replace(b"1.1000,", b",", 1))
    assert "CSV_ENCODING_OR_FORMAT_INVALID" in codes(b"\xff")
    assert "NO_OBSERVATIONS" in codes(csv_bytes(candles()).splitlines()[0] + b"\n")
    assert "FILE_SIZE_LIMIT" in codes(b"x" * (MAX_FILE_BYTES + 1))


def test_duplicate_json_keys_refused(tmp_path: Path) -> None:
    path = tmp_path / "manifest.json"
    path.write_text('{"source":"first","source":"second"}')
    with pytest.raises(ValueError, match="Duplicate JSON"):
        load_manifest(path)


def test_provider_failure_is_not_an_empty_success() -> None:
    class Broken(CSVProvider):
        def observations(self, raw: bytes, metadata: Manifest):
            raise RuntimeError("TEST_ONLY unavailable provider")

    report, _ = validate(b"", manifest(), now=NOW, provider=Broken())
    assert report.status == "REJECTED" and "PROVIDER_FAILURE" in {i.code for i in report.issues}


def test_weekend_closure_uses_declared_sessions_not_imputation() -> None:
    from datetime import UTC, datetime

    friday = datetime(2026, 10, 30, 21, 59, tzinfo=UTC)
    monday = datetime(2026, 11, 2, 0, 0, tzinfo=UTC)
    rows = candles()[:2]
    for row, at in zip(rows, [friday, monday]):
        row["opened_at"] = at.isoformat()
        row["available_at"] = (at + timedelta(minutes=1)).isoformat()
    metadata = manifest(
        period_start=friday,
        period_end=monday + timedelta(minutes=1),
        sessions=[
            {"weekday": 4, "start_minute": 0, "end_minute": 1320},
            {"weekday": 0, "start_minute": 0, "end_minute": 1440},
        ],
    )
    report, observations = validate(csv_bytes(rows), metadata, now=NOW)
    assert report.status == "ACCEPTED" and report.expected_candles == 2
    assert report.scheduled_closed_intervals > 0 and len(observations) == 2


def test_session_timezone_handles_daylight_saving() -> None:

    # Monday after US DST ends: 12:00 UTC is 07:00 New York, not 08:00.
    metadata = manifest(
        session_timezone="America/New_York",
        sessions=[{"weekday": 0, "start_minute": 420, "end_minute": 480}],
    )
    assert validate(csv_bytes(candles()), metadata, now=NOW)[0].status == "ACCEPTED"
    wrong = manifest(
        session_timezone="America/New_York",
        sessions=[{"weekday": 0, "start_minute": 480, "end_minute": 540}],
    )
    assert validate(csv_bytes(candles()), wrong, now=NOW)[0].status == "REJECTED"


def test_row_and_issue_limits_are_enforced(monkeypatch: pytest.MonkeyPatch) -> None:
    import services.market_data.providers as providers

    monkeypatch.setattr(providers, "MAX_ROWS", 2)
    assert "ROW_LIMIT" in codes(csv_bytes(candles()))
    rows = [candles()[0]] * 110
    # Restore the row bound to test the independent diagnostic cap.
    monkeypatch.setattr(providers, "MAX_ROWS", 100_000)
    report, _ = validate(csv_bytes(rows), manifest(), now=NOW)
    assert report.error_count > 100 and len(report.issues) == 100 and report.issues_truncated


def test_cli_offline_validation_does_not_require_database(tmp_path: Path) -> None:
    import os
    import subprocess

    csv_path = tmp_path / "TEST_ONLY.csv"
    csv_path.write_bytes(csv_bytes(candles()))
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(manifest().model_dump_json())
    result = subprocess.run(
        [
            PYTHON,
            "scripts/import_market_data.py",
            "--csv",
            str(csv_path),
            "--manifest",
            str(manifest_path),
            "--validate-only",
        ],
        env={**os.environ, "DATABASE_URL": "deliberately invalid"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert (
        result.returncode == 0 and "ACCEPTED" in result.stdout and "no persistence" in result.stdout
    )
    csv_path.write_bytes(csv_bytes(candles()[::2]))
    result = subprocess.run(
        [
            PYTHON,
            "scripts/import_market_data.py",
            "--csv",
            str(csv_path),
            "--manifest",
            str(manifest_path),
            "--validate-only",
        ],
        env={**os.environ, "DATABASE_URL": "deliberately invalid"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2 and "REJECTED" in result.stdout
