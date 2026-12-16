from decimal import Decimal

import pytest

from services.market_data.exness_ticks import stage
from services.market_data.research_candles import build, public_summaries, save
from tests.unit.test_exness_tick_staging import HEADER, ROW, archive


def aggregate(tmp_path, rows):
    source = archive(tmp_path, HEADER + rows)
    output = tmp_path / "raw.sqlite"
    stage(source, output, symbol="EURUSD", year=2026, month=10)
    return build(output)


def test_edges_conflicting_at_first_timestamp_are_not_chosen(tmp_path):
    result = aggregate(tmp_path, ROW + ROW.replace("1.13265", "1.13266"))
    candle = result["candles"][0]
    assert candle["bid_open"] is candle["ask_open"] is None
    assert candle["bid_close"] is candle["ask_close"] is None
    assert candle["opening_timestamp_conflict"] and candle["closing_timestamp_conflict"]
    assert Decimal(candle["bid_low"]) == Decimal("1.13265")
    assert candle["ask_high"] == "1.1327099999999999"
    assert result["source_ticks"] == 2 and result["backtest_eligible"] is False


def test_interior_duplicates_do_not_make_unique_close_ambiguous(tmp_path):
    rows = (
        ROW
        + ROW.replace("00:00:01.069", "00:05:00.000")
        + ROW.replace("00:00:01.069", "00:05:00.000").replace("1.13265", "1.13266")
        + ROW.replace("00:00:01.069", "00:14:59.000")
    )
    result = aggregate(tmp_path, rows)
    candle = result["candles"][0]
    assert candle["bid_open"] == candle["bid_close"] == "1.13265"
    assert not candle["closing_timestamp_conflict"]
    assert candle["ticks"] == 4 and candle["available_at"] is None


def test_exact_boundary_starts_new_bar_and_empty_bar_not_filled(tmp_path):
    result = aggregate(
        tmp_path,
        ROW
        + ROW.replace("00:00:01.069", "00:15:00.000")
        + ROW.replace("00:00:01.069", "00:45:00.000"),
    )
    assert result["candle_count"] == 3
    assert [c["source_sequence_start"] for c in result["candles"]] == [1, 2, 3]
    assert result["candles"][1]["opened_at"].endswith("00:15:00+00:00")
    assert result["candles"][2]["opened_at"].endswith("00:45:00+00:00")
    assert all(c["coverage"] == "UNVERIFIED" for c in result["candles"])


def test_same_price_duplicates_have_unambiguous_edges_and_save_exclusive(tmp_path):
    result = aggregate(tmp_path, ROW * 2)
    assert result["ambiguous_edge_candles"] == 0
    output = tmp_path / "summaries.json"
    save(result, output)
    before = output.read_bytes()
    with pytest.raises(FileExistsError):
        save(result, output)
    assert output.read_bytes() == before


@pytest.mark.parametrize("minutes", [1, 5])
def test_strategy_timeframes_use_original_ticks(tmp_path, minutes):
    source = archive(tmp_path, HEADER + ROW + ROW.replace("00:00:01.069", "00:05:00.000"))
    output = tmp_path / "raw.sqlite"
    stage(source, output, symbol="EURUSD", year=2026, month=10)
    result = build(output, minutes=minutes)
    assert result["timeframe"] == f"M{minutes}"
    assert result["source_ticks"] == 2 and result["candle_count"] == 2
    assert result["candles"][0]["closed_at"].endswith(f"00:{minutes:02d}:00+00:00")
    assert result["candles"][1]["opened_at"].endswith("00:05:00+00:00")


def test_public_summaries_omit_candles_and_cannot_unlock(tmp_path):
    empty = public_summaries(tmp_path / "missing")
    assert empty["status"] == "NO_STORED_SUMMARIES"
    assert empty["import"] == "NOT_ATTEMPTED"
    assert empty["live_unlocked"] is False
    result = aggregate(tmp_path, ROW * 2)
    folder = tmp_path / "summaries"
    folder.mkdir()
    save(result, folder / "EURUSD-2026-10.m15-research.json")
    (folder / "EURUSD-2026-10.coverage.json").write_text(
        '{"symbol":"EURUSD","candles":1,"interval_gaps":[],'
        '"session_schedule":"UNVERIFIED","backtest_eligible":false,'
        '"execution_eligible":false}'
    )
    report = public_summaries(folder)
    assert report["status"] == "UNVERIFIED_PAIRED_RESEARCH_SUMMARIES"
    assert report["file_count"] == 2
    assert all("candles" not in item for item in report["files"])
    assert report["backtest_eligible"] is False
    assert report["session_schedule"] == "UNVERIFIED"
    (folder / "BAD-research.json").write_text(
        '{"schema_version":1,"state":"UNVERIFIED_PAIRED_RESEARCH_SUMMARIES",'
        '"symbol":"EURUSD","timeframe":"M15","candle_count":1,'
        '"session_schedule":"UNVERIFIED","coverage":"UNVERIFIED",'
        '"research_import_eligible":false,"backtest_eligible":true,'
        '"execution_eligible":false,"candles":[]}'
    )
    blocked = public_summaries(folder)
    assert blocked["status"] == "SUMMARIES_UNUSABLE"
    assert blocked["live_unlocked"] is False


@pytest.mark.parametrize("minutes", [0, 2, 60, True])
def test_invalid_timeframe_rejected_before_read(tmp_path, minutes):
    with pytest.raises(ValueError):
        build(tmp_path / "missing.sqlite", minutes=minutes)
