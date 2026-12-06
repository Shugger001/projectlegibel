"""One explicitly started MT5 demo execution smoke test."""

import argparse
import json
import os
import time
from datetime import UTC, datetime, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from pathlib import Path
from typing import Any, TextIO

from windows.mt5_execution_bridge.reader import ProbeProfile, epoch_ms, load_terminal, money

MAX_VOLUME = Decimal("0.01")
MAX_SPREAD_POINTS = 30
MAX_STOP_POINTS = 100
FOK_FLAG = 1


def check_account(api: Any, profile: ProbeProfile) -> None:
    account, terminal = api.account_info(), api.terminal_info()
    if (
        account is None
        or terminal is None
        or not terminal.connected
        or not terminal.trade_allowed
        or terminal.tradeapi_disabled
        or not account.trade_allowed
        or not account.trade_expert
        or account.trade_mode != api.ACCOUNT_TRADE_MODE_DEMO
        or (account.login, account.server, account.company)
        != (profile.expected_login, profile.expected_server, profile.expected_company)
    ):
        raise ValueError(
            "The explicitly configured demo account must be connected and trade enabled"
        )


def event(journal: TextIO, name: str, **fields: Any) -> None:
    journal.write(
        json.dumps({"time": datetime.now(UTC).isoformat(), "event": name, **fields}) + "\n"
    )
    journal.flush()
    os.fsync(journal.fileno())


def request(
    api: Any, profile: ProbeProfile, symbol: str, volume: Decimal, *, position: int = 0
) -> dict[str, Any]:
    info = api.symbol_info(symbol)
    if info is None or not info.filling_mode & FOK_FLAG:
        raise ValueError("Symbol must support fill-or-kill")
    deadline = time.monotonic() + 20
    max_age = timedelta(seconds=profile.max_quote_age_seconds)
    while True:
        quote = api.symbol_info_tick(symbol)
        if quote is not None:
            age = datetime.now(UTC) - epoch_ms(quote.time_msc)
            if timedelta(0) <= age <= max_age:
                break
        if time.monotonic() >= deadline:
            raise ValueError("No fresh broker quote arrived within 20 seconds")
        time.sleep(0.2)
    bid, ask, point = money(quote.bid), money(quote.ask), money(info.point)
    if not 0 < bid <= ask or point <= 0:
        raise ValueError("Invalid broker quote or point size")
    result = {
        "action": api.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": float(volume),
        "type": api.ORDER_TYPE_SELL if position else api.ORDER_TYPE_BUY,
        "price": float(bid if position else ask),
        "deviation": 5,
        "type_filling": api.ORDER_FILLING_FOK,
        "magic": 18760422,
        "comment": "Legibel demo smoke test",
    }
    if position:
        result["position"] = position
    else:
        if (ask - bid) / point > MAX_SPREAD_POINTS:
            raise ValueError("Opening spread exceeds the demo test limit")
        stop_distance = max(10, info.trade_stops_level + 2)
        grid = money(info.trade_tick_size)
        if grid <= 0:
            raise ValueError("Invalid broker tick size")
        stop = ((bid - stop_distance * point) / grid).to_integral_value(rounding=ROUND_FLOOR) * grid
        if (
            stop <= 0
            or ((ask - stop) / point).to_integral_value(rounding=ROUND_CEILING) > MAX_STOP_POINTS
        ):
            raise ValueError("Broker protective stop exceeds the demo test limit")
        result["sl"] = float(stop)
    return result


def submit(
    api: Any, profile: ProbeProfile, journal: TextIO, leg: str, order: dict[str, Any]
) -> Any:
    check_account(api, profile)
    checked = api.order_check(order)
    if checked is None or checked.retcode != 0:
        raise ValueError(f"{leg} order check rejected: {getattr(checked, 'retcode', None)}")
    check_account(api, profile)
    event(journal, "submission_started", leg=leg, request=order)
    result = api.order_send(order)
    event(
        journal,
        "submission_returned",
        leg=leg,
        retcode=getattr(result, "retcode", None),
        order_id=getattr(result, "order", None),
        deal_id=getattr(result, "deal", None),
    )
    if (
        result is None
        or result.retcode != api.TRADE_RETCODE_DONE
        or min(result.order, result.deal) <= 0
    ):
        raise ValueError(f"{leg} submission outcome requires broker inspection")
    return result


def broker_fill(api: Any, profile: ProbeProfile, response: Any, entry: int, symbol: str) -> Any:
    deadline = time.monotonic() + 12
    start = datetime.now(UTC) - timedelta(minutes=1)
    while True:
        check_account(api, profile)
        rows = api.history_deals_get(ticket=response.order) or ()
        matches = [row for row in rows if row.ticket == response.deal]
        if not matches:
            end = datetime.now(UTC) + timedelta(seconds=2)
            rows = api.history_deals_get(start, end, group=symbol) or ()
            matches = [row for row in rows if row.ticket == response.deal]
        if matches:
            fill = matches[0]
            if (
                len(matches) == 1
                and fill.order == response.order
                and fill.position_id > 0
                and fill.entry == entry
                and fill.symbol == symbol
            ):
                return fill
            raise ValueError("Broker fill identity did not match the submission")
        if time.monotonic() >= deadline:
            raise ValueError("Broker fill did not appear in history within 12 seconds")
        time.sleep(0.25)


def run(api: Any, profile: ProbeProfile, symbol: str, journal: TextIO, execute: bool) -> None:
    if symbol not in profile.symbols:
        raise ValueError("Choose an exact symbol from the demo profile")
    try:
        if api.initialize(profile.terminal_path, timeout=profile.timeout_ms) is not True:
            raise ValueError("MT5 initialization failed")
        check_account(api, profile)
        if api.positions_get() != () or api.orders_get() != ():
            raise ValueError("The demo account must start with zero positions and pending orders")
        info = api.symbol_info(symbol)
        if info is None:
            raise ValueError("The configured symbol is unavailable in MT5")
        volume = money(info.volume_min)
        step = money(info.volume_step)
        if not 0 < volume <= min(MAX_VOLUME, money(info.volume_max)) or step <= 0 or volume % step:
            raise ValueError("Broker minimum volume exceeds the test cap or fails the volume step")
        opening = request(api, profile, symbol, volume)
        event(journal, "preflight", server=profile.expected_server, symbol=symbol, execute=execute)
        if not execute:
            checked = api.order_check(opening)
            if checked is None or checked.retcode != 0:
                raise ValueError(
                    f"Opening order check rejected: {getattr(checked, 'retcode', None)}"
                )
            event(journal, "preflight_passed")
            return
        first = submit(api, profile, journal, "open", opening)
        opened = broker_fill(api, profile, first, api.DEAL_ENTRY_IN, symbol)
        event(journal, "opening_fill", position_id=opened.position_id, deal_id=opened.ticket)
        positions = api.positions_get(symbol=symbol)
        if not positions or len(positions) != 1:
            raise ValueError("Opening position is no longer visible or is ambiguous")
        position = positions[0]
        if (
            position.identifier != opened.position_id
            or position.type != api.POSITION_TYPE_BUY
            or position.symbol != symbol
            or opened.symbol != symbol
            or opened.type != api.DEAL_TYPE_BUY
            or money(opened.volume) != volume
            or money(position.volume) != volume
        ):
            raise ValueError("Opening position did not match the demo test")
        closing = request(api, profile, symbol, volume, position=position.ticket)
        second = submit(api, profile, journal, "close", closing)
        closed = broker_fill(api, profile, second, api.DEAL_ENTRY_OUT, symbol)
        remaining = api.positions_get()
        if (
            closed.position_id != opened.position_id
            or closed.symbol != symbol
            or closed.type != api.DEAL_TYPE_SELL
            or money(closed.volume) != volume
            or remaining is None
            or any(p.identifier == opened.position_id for p in remaining)
        ):
            raise ValueError("Closing fill or resulting position state did not match")
        event(journal, "closing_fill", position_id=closed.position_id, deal_id=closed.ticket)
        event(journal, "completed", position_id=opened.position_id)
    finally:
        api.shutdown()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--journal", type=Path, required=True)
    parser.add_argument("--execute-demo", action="store_true")
    args = parser.parse_args()
    try:
        profile = ProbeProfile.model_validate_json(args.profile.read_bytes())
        with args.journal.open("x", encoding="utf-8") as journal:
            try:
                run(load_terminal(), profile, args.symbol, journal, args.execute_demo)
            except Exception as exc:
                event(journal, "stopped", error_type=type(exc).__name__)
                raise
    except Exception as exc:
        parser.exit(
            1, f"Demo test stopped: {exc}. Inspect MT5 and the journal before any new attempt.\n"
        )
    print(
        f"Demo {'round trip recorded' if args.execute_demo else 'preflight passed'}: {args.journal}"
    )


if __name__ == "__main__":
    main()
