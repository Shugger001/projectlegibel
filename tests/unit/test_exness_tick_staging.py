import sqlite3
from zipfile import ZipFile

import pytest

from services.market_data.exness_ticks import stage

HEADER = '"Exness","Symbol","Timestamp","Bid","Ask"\n'
ROW = '"exness","EURUSD","2026-10-01 00:00:01.069Z",1.13265,1.1327099999999999\n'


def archive(tmp_path, content, name="Exness_EURUSD_2026_10.csv"):
    path = tmp_path / "source.zip"
    with ZipFile(path, "w") as z:
        z.writestr(name, content)
    return path


def test_lossless_duplicate_precision_and_no_approval(tmp_path):
    source = archive(tmp_path, HEADER + ROW * 2)
    output = tmp_path / "stage.sqlite"
    result = stage(source, output, symbol="EURUSD", year=2026, month=10)
    assert result["rows"] == 2 and result["duplicate_timestamps"] == 1
    assert result["prices_over_10_decimal_places"] == 2
    assert result["backtest_eligible"] is False and result["normalization"] == "NONE"
    with sqlite3.connect(output) as db:
        assert db.execute(
            "SELECT sequence, ask_text FROM raw_ticks ORDER BY sequence"
        ).fetchall() == [(1, "1.1327099999999999"), (2, "1.1327099999999999")]
    original = output.read_bytes()
    with pytest.raises(ValueError):
        stage(source, output, symbol="EURUSD", year=2026, month=10)
    assert output.read_bytes() == original


@pytest.mark.parametrize(
    "content",
    [
        HEADER,
        HEADER + ROW.replace("EURUSD", "GBPUSD"),
        HEADER + ROW.replace("2026-10", "2026-09"),
        HEADER + ROW.replace("1.13265", "2.0"),
        HEADER + ROW.replace("1.13265", "NaN"),
        HEADER + ROW.replace('Z"', '"'),
        HEADER + ROW + ROW.replace("01.069", "00.001"),
        HEADER + ROW.replace("1.13265", "-1"),
        HEADER + ROW.replace('"exness"', '"other"'),
    ],
)
def test_invalid_input_leaves_no_artifact(tmp_path, content):
    source = archive(tmp_path, content)
    output = tmp_path / "stage.sqlite"
    with pytest.raises(ValueError):
        stage(source, output, symbol="EURUSD", year=2026, month=10)
    assert not output.exists() and not list(tmp_path.glob("*.staging"))


def test_untrusted_archive_path_not_extracted(tmp_path):
    source = archive(tmp_path, HEADER + ROW, "../escape.csv")
    with pytest.raises(ValueError):
        stage(source, tmp_path / "stage.sqlite", symbol="EURUSD", year=2026, month=10)
    assert not (tmp_path.parent / "escape.csv").exists()
