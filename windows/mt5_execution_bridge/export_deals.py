"""Export bounded, read-only historical deal evidence from the configured demo account."""

import argparse
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from windows.mt5_execution_bridge.inventory import InventoryAPI, deal, order
from windows.mt5_execution_bridge.reader import ProbeProfile, load_terminal


def collect(
    api: InventoryAPI, profile: ProbeProfile, start: datetime, end: datetime
) -> dict[str, Any]:
    if (
        start.utcoffset() != timedelta(0)
        or end.utcoffset() != timedelta(0)
        or not start < end <= datetime.now(UTC)
        or end - start > timedelta(days=31)
    ):
        raise ValueError("Use a past UTC window of at most 31 days")

    def check_identity() -> None:
        account = api.account_info()
        terminal = api.terminal_info()
        if (
            account is None
            or terminal is None
            or terminal.connected is not True
            or (account.login, account.server, account.company)
            != (profile.expected_login, profile.expected_server, profile.expected_company)
            or account.trade_mode != api.ACCOUNT_TRADE_MODE_DEMO
        ):
            raise ValueError("Configured demo terminal is unavailable")

    try:
        if api.initialize(profile.terminal_path, timeout=profile.timeout_ms) is not True:
            raise ValueError("Terminal initialization failed")
        check_identity()
        order_count = api.history_orders_total(start, end)
        deal_count = api.history_deals_total(start, end)
        for count in (order_count, deal_count):
            if type(count) is not int or not 0 <= count <= 2000:
                raise ValueError("History unavailable or too large. Try a shorter window.")
        raw_orders = api.history_orders_get(start, end)
        raw_deals = api.history_deals_get(start, end)
        if (
            raw_orders is None
            or raw_deals is None
            or len(raw_orders) != order_count
            or len(raw_deals) != deal_count
            or api.history_orders_total(start, end) != order_count
            or api.history_deals_total(start, end) != deal_count
        ):
            raise ValueError("History changed or could not be read consistently")
        orders = [order(item) for item in raw_orders]
        deals = [deal(api, item) for item in raw_deals]
        if any(not start <= d.occurred_at <= end for d in deals):
            raise ValueError("Deal falls outside requested UTC window")
        for records in (orders, deals):
            if len({item.ticket for item in records}) != len(records):
                raise ValueError("Duplicate broker ticket")
        check_identity()
        return {
            "kind": "MT5_DEMO_DEAL_EXPORT",
            "server": profile.expected_server,
            "company": profile.expected_company,
            "window_start": start.isoformat(),
            "window_end": end.isoformat(),
            "captured_at": datetime.now(UTC).isoformat(),
            "orders": [item.model_dump(mode="json") for item in orders],
            "deals": [item.model_dump(mode="json") for item in deals if item.occurred_at < end],
        }
    finally:
        api.shutdown()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--start", type=datetime.fromisoformat, required=True)
    parser.add_argument("--end", type=datetime.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        profile = ProbeProfile.model_validate_json(args.profile.read_bytes())
        report = collect(cast(InventoryAPI, load_terminal()), profile, args.start, args.end)
        serialized = json.dumps(report, indent=2)
        with args.output.open("x", encoding="utf-8") as output:
            output.write(serialized + "\n")
        print(f"Saved {len(report['deals'])} deals and {len(report['orders'])} orders.")
        return 0
    except Exception:
        print("Deal export failed. Check the demo terminal, UTC dates and output path.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
