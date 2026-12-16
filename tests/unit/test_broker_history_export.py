import json
from datetime import timedelta
from zipfile import ZipFile

import pytest

from services.mt5_bridge.research_exports import inspect_export, public_exports
from tests.market_helpers import NOW
from tests.unit.test_bridge_transport import pairing
from tests.unit.test_mt5_bridge import FakeTerminal, profile
from windows.mt5_execution_bridge.export_rates import collect, publish


class HistoryTerminal(FakeTerminal):
    TIMEFRAME_M15 = 15

    def __init__(self):
        super().__init__()
        end = NOW.replace(minute=NOW.minute // 15 * 15, second=0, microsecond=0)
        self.rows = [
            dict(
                time=int((end - timedelta(minutes=m)).timestamp()),
                open=1.1001,
                high=1.1003,
                low=1.1,
                close=1.1002,
                tick_volume=12,
                spread=1,
                real_volume=0,
            )
            for m in (30, 15)
        ]

    def copy_rates_range(self, symbol, timeframe, start, end):
        assert timeframe == 15 and start.utcoffset() == timedelta(0)
        assert end.second == 59
        return self.rows

    def symbol_info_tick(self, symbol):
        raise AssertionError("History export must not require live quotes")


def test_roundtrip_raw_history_is_authenticated_but_never_approved(tmp_path):
    api = HistoryTerminal()
    export = collect(api, profile(), clock=lambda: NOW)
    assert api.closed
    path = tmp_path / "history.zip"
    publish(export, path, pairing())
    result = inspect_export(path, pairing())
    assert result["rows"] == 2 and not result["backtest_eligible"]
    assert not result["research_import_eligible"] and not result["execution_eligible"]
    with ZipFile(path) as z:
        manifest = json.loads(z.read("manifest.json"))
        assert "expected_login" not in manifest and "secret" not in manifest
        assert manifest["data_rights"] == "UNVERIFIED"
    with pytest.raises(FileExistsError):
        publish(export, path, pairing())
    with pytest.raises(ValueError):
        inspect_export(path, pairing().model_copy(update={"bridge_id": "OTHER"}))


def test_public_exports_cannot_import_or_unlock(tmp_path):
    missing = public_exports(tmp_path / "empty", tmp_path / "missing.json")
    assert missing["status"] == "PAIRING_UNAVAILABLE"
    assert missing["import"] == "NOT_ATTEMPTED"
    assert missing["backtest_eligible"] is False
    assert missing["live_unlocked"] is False
    pairing_path = tmp_path / "pairing.json"
    stored = json.loads(pairing().model_dump_json())
    stored["secret"] = pairing().secret.get_secret_value()
    pairing_path.write_text(json.dumps(stored))
    empty = public_exports(tmp_path / "empty", pairing_path)
    assert empty["status"] == "NO_STORED_EXPORT"
    assert empty["execution_eligible"] is False
    api = HistoryTerminal()
    export = collect(api, profile(), clock=lambda: NOW)
    folder = tmp_path / "exports"
    folder.mkdir()
    publish(export, folder / "history.zip", pairing())
    reviewed = public_exports(folder, pairing_path)
    assert reviewed["status"] == "AUTHENTICATED_RAW_EXPORT_REVIEWED"
    assert reviewed["import"] == "NOT_ATTEMPTED"
    assert reviewed["research_import_eligible"] is False
    assert reviewed["backtest_eligible"] is False
    assert reviewed["data_rights"] == "UNVERIFIED"
    assert reviewed["files"][0]["execution_eligible"] is False


@pytest.mark.parametrize(
    "fault",
    [
        "empty",
        "none",
        "duplicate",
        "reverse",
        "current",
        "ohlc",
        "nan",
        "bool_volume",
        "string_price",
        "account_switch",
        "live",
        "disconnected",
    ],
)
def test_invalid_broker_history_fails_closed(fault):
    api = HistoryTerminal()
    if fault == "empty":
        api.rows = []
    elif fault == "none":
        api.rows = None
    elif fault == "duplicate":
        api.rows[1] = dict(api.rows[0])
    elif fault == "reverse":
        api.rows.reverse()
    elif fault == "current":
        api.rows[-1]["time"] += 900
    elif fault == "ohlc":
        api.rows[0]["high"] = 1.0
    elif fault == "nan":
        api.rows[0]["open"] = float("nan")
    elif fault == "bool_volume":
        api.rows[0]["tick_volume"] = True
    elif fault == "string_price":
        api.rows[0]["open"] = "1.1001"
    elif fault == "account_switch":
        api.switch_account = True
    elif fault == "live":
        api.account.trade_mode = 2
    elif fault == "disconnected":
        api.terminal.connected = False
    with pytest.raises((ValueError, RuntimeError)):
        collect(api, profile(), clock=lambda: NOW)
    assert api.closed


@pytest.mark.parametrize("target", ["series-01.csv", "manifest.json"])
def test_tampered_archive_rejected(tmp_path, target):
    path = tmp_path / "source.zip"
    publish(collect(HistoryTerminal(), profile(), clock=lambda: NOW), path, pairing())
    altered = tmp_path / "altered.zip"
    with ZipFile(path) as source, ZipFile(altered, "w") as dest:
        for name in source.namelist():
            data = source.read(name)
            if name == target:
                data = (
                    data.replace(b"1.1001", b"1.1002")
                    if target.endswith("csv")
                    else data.replace(b"TEST_ONLY", b"OTHER")
                )
            dest.writestr(name, data)
    with pytest.raises(ValueError):
        inspect_export(altered, pairing())
