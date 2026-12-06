from datetime import timedelta
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest
from pydantic import ValidationError

from services.mt5_bridge.protocol import ObservationEnvelope, sign, verify_observation
from tests.market_helpers import NOW
from windows.mt5_execution_bridge.reader import ProbeProfile, load_terminal, observe


class FakeTerminal:
    """TEST_ONLY terminal-shaped fixture, never a broker connection."""

    __version__ = "TEST_ONLY"
    ACCOUNT_TRADE_MODE_DEMO = 0
    POSITION_TYPE_BUY = 0
    POSITION_TYPE_SELL = 1

    def __init__(self):
        self.closed = False
        self.account_reads = 0
        self.switch_account = False
        self.account = NS(
            login=101,
            server="TEST_ONLY",
            company="TEST_ONLY",
            trade_mode=0,
            currency="USD",
            balance=1000.0,
            equity=1000.0,
            margin_free=1000.0,
            trade_allowed=False,
            trade_expert=False,
        )
        self.terminal = NS(connected=True, build=1, trade_allowed=False, tradeapi_disabled=True)
        self.tick = NS(bid=1.1, ask=1.1001, time_msc=int(NOW.timestamp()) * 1000)
        self.spec = NS(
            name="TEST_EURUSD",
            digits=4,
            select=True,
            currency_base="EUR",
            currency_profit="USD",
            trade_tick_size=0.0001,
            trade_tick_value_loss=1.0,
            trade_contract_size=100000.0,
            volume_min=0.01,
            volume_max=10.0,
            volume_step=0.01,
            trade_stops_level=0,
            trade_freeze_level=0,
            point=0.0001,
            trade_mode=0,
        )
        self.positions = ()

    def initialize(self, path, *, timeout):
        return True

    def shutdown(self):
        self.closed = True

    def terminal_info(self):
        return self.terminal

    def account_info(self):
        self.account_reads += 1
        if self.switch_account and self.account_reads > 1:
            return NS(**{**vars(self.account), "login": 202})
        return self.account

    def symbol_info(self, symbol):
        return self.spec

    def symbol_info_tick(self, symbol):
        return self.tick

    def positions_get(self):
        return self.positions

    def order_send(self, *args, **kwargs):
        raise AssertionError("Read-only probe must never submit orders")


def profile():
    return ProbeProfile(
        terminal_path=r"C:\MT5\terminal64.exe",
        expected_login=101,
        expected_server="TEST_ONLY",
        expected_company="TEST_ONLY",
        symbols=("TEST_EURUSD",),
    )


def observation():
    api = FakeTerminal()
    value = observe(api, profile(), clock=lambda: NOW)
    assert api.closed
    return value


def envelope():
    return sign(
        ObservationEnvelope(
            message_id=uuid4(),
            bridge_id="TEST_ONLY",
            sent_at=NOW,
            expires_at=NOW + timedelta(seconds=5),
            payload=observation(),
            signature="0" * 64,
        ),
        KEY,
    )


KEY = b"TEST_ONLY_NOT_A_REAL_KEY_0123456789"


def verify(raw, path, **changes):
    return verify_observation(
        raw,
        key=KEY,
        bridge_id="TEST_ONLY",
        expected_login=101,
        expected_server="TEST_ONLY",
        expected_company="TEST_ONLY",
        journal=path,
        now=changes.pop("now", NOW),
        **changes,
    )


def test_read_only_observation_preserves_demo_identity_and_never_reconciles():
    value = observation()
    assert value.account.mode == "DEMO" and not value.execution_eligible
    assert value.reconciliation_status == "UNVERIFIED" and value.positions == ()
    assert value.quotes[0].symbol == "TEST_EURUSD"


@pytest.mark.parametrize(
    "kind", ["real", "identity", "disconnected", "stale", "crossed", "missing_positions", "switch"]
)
def test_unsafe_or_missing_terminal_state_refuses_observation_and_shuts_down(kind):
    api = FakeTerminal()
    if kind == "real":
        api.account.trade_mode = 2
    if kind == "identity":
        api.account.server = "WRONG"
    if kind == "disconnected":
        api.terminal.connected = False
    if kind == "stale":
        api.tick.time_msc -= 3000
    if kind == "crossed":
        api.tick.ask = 1.0
    if kind == "missing_positions":
        api.positions = None
    if kind == "switch":
        api.switch_account = True
    with pytest.raises((RuntimeError, ValueError)):
        observe(api, profile(), clock=lambda: NOW)
    assert api.closed


def test_mac_loader_cannot_import_windows_dependency(monkeypatch):
    import windows.mt5_execution_bridge.reader as reader

    monkeypatch.setattr(reader.sys, "platform", "darwin")
    monkeypatch.setattr(
        reader.importlib, "import_module", lambda name: pytest.fail("MT5 import attempted on macOS")
    )
    with pytest.raises(RuntimeError, match="Windows x64"):
        load_terminal()


def test_authentication_replay_restart_and_expiration(tmp_path):
    value = envelope()
    raw = value.model_dump_json().encode()
    journal = tmp_path / "seen.sqlite3"
    assert verify(raw, journal).message_id == value.message_id
    with pytest.raises(ValueError, match="Repeated"):
        verify(raw, journal)  # New database connection, same on-disk replay journal.
    with pytest.raises(ValueError, match="freshness"):
        verify(envelope().model_dump_json().encode(), journal, now=NOW + timedelta(seconds=5))


def test_tampering_does_not_consume_authentic_message_id(tmp_path):
    value = envelope()
    changed = value.model_copy(update={"bridge_id": "WRONG"})
    journal = tmp_path / "seen.sqlite3"
    with pytest.raises(ValueError, match="authentication"):
        verify(changed.model_dump_json().encode(), journal)
    assert verify(value.model_dump_json().encode(), journal).message_id == value.message_id


def test_protocol_has_no_order_message_or_live_mode():
    raw = envelope().model_dump(mode="json")
    with pytest.raises(ValidationError):
        ObservationEnvelope.model_validate({**raw, "kind": "ORDER"})
    raw["payload"]["account"]["mode"] = "LIVE_ENABLED"
    with pytest.raises(ValidationError):
        ObservationEnvelope.model_validate(raw)


def test_stale_probe_reports_reason_without_creating_observation(tmp_path, monkeypatch, capsys):
    from windows.mt5_execution_bridge import probe
    from windows.mt5_execution_bridge.reader import StaleBrokerQuote

    api = FakeTerminal()
    api.tick.time_msc -= 60_000
    with pytest.raises(StaleBrokerQuote):
        observe(api, profile(), clock=lambda: NOW)
    assert api.closed

    config = tmp_path / "profile.json"
    config.write_text(profile().model_dump_json())
    output = tmp_path / "observation.json"
    monkeypatch.setattr("sys.argv", ["probe", "--profile", str(config), "--output", str(output)])
    monkeypatch.setattr(probe, "load_terminal", lambda: FakeTerminal())
    monkeypatch.setattr(probe.Path, "is_file", lambda self: True)

    def stale(*args, **kwargs):
        raise StaleBrokerQuote("Broker quote is stale")

    monkeypatch.setattr(probe, "observe", stale)
    assert probe.main() == 2
    assert not output.exists()
    import json

    status = json.loads(capsys.readouterr().err)
    assert status["status"] == "STALE_BROKER_QUOTES"
    assert status["observation_saved"] is False
    assert status["execution_eligible"] is False


def test_future_quote_is_explicitly_rejected_and_terminal_closed():
    api = FakeTerminal()
    api.tick.time_msc += 1000
    with pytest.raises(RuntimeError, match="timestamp is in the future"):
        observe(api, profile(), clock=lambda: NOW)
    assert api.closed


def test_diagnostics_do_not_expose_exception_inputs_or_account_values():
    from windows.mt5_execution_bridge.diagnostics import reason

    assert reason(RuntimeError("Terminal disconnected")) == "TERMINAL_DISCONNECTED"
    assert (
        reason(RuntimeError("Probe collection exceeded freshness limit")) == "COLLECTION_TOO_SLOW"
    )
    assert reason(RuntimeError("SECRET_TEST_ONLY")) == "TERMINAL_READ_FAILED"
    assert "SECRET" not in reason(ValueError("SECRET_TEST_ONLY"))
    api = FakeTerminal()
    api.account.currency = "SECRET_TEST_ONLY"
    with pytest.raises(ValidationError) as exc:
        observe(api, profile(), clock=lambda: NOW)
    assert reason(exc.value) == "TERMINAL_DATA_INVALID:currency"


def test_broker_quote_normalizes_only_binary_double_noise():
    from decimal import Decimal

    from windows.mt5_execution_bridge.reader import quote_price

    assert quote_price(0.1 + 0.2, 1, 0.1) == Decimal("0.3")
    assert quote_price(1.1001000000000003, 4, 0.0001) == Decimal("1.1001")
    api = FakeTerminal()
    api.tick.bid = 1.1000000000000003
    api.tick.ask = 1.1001000000000003
    result = observe(api, profile(), clock=lambda: NOW)
    assert result.quotes[0].bid == Decimal("1.1000")
    assert result.quotes[0].ask == Decimal("1.1001")
    assert not result.execution_eligible and api.closed


@pytest.mark.parametrize(
    "value,digits,point",
    [
        (1.10015, 4, 0.0001),
        ("1.100100000001", 4, 0.0001),
        (1.1, 11, 1e-11),
        (1.1, True, 0.1),
        (1.1, 4, 0.001),
        (float("inf"), 4, 0.0001),
    ],
)
def test_broker_quote_precision_mismatch_is_not_silently_rounded(value, digits, point):
    from windows.mt5_execution_bridge.reader import quote_price

    with pytest.raises(ValueError):
        quote_price(value, digits, point)


def test_normalization_cannot_hide_a_crossed_raw_quote():
    api = FakeTerminal()
    api.tick.bid = 1.1001000000000003
    api.tick.ask = 1.1001
    with pytest.raises(ValueError, match="Crossed broker quote"):
        observe(api, profile(), clock=lambda: NOW)
    assert api.closed
