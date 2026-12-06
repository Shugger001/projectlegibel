"""Read-only bounded order/deal evidence; no execution API is exposed."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Protocol
from urllib.request import Request
from uuid import uuid4

from services.mt5_bridge.inventory import (
    DealEvidence,
    Inventory,
    InventoryReport,
    OrderEvidence,
    PositionEvidence,
    signature,
)
from services.mt5_bridge.transport import Pairing
from windows.mt5_execution_bridge.reader import (
    ProbeProfile,
    TerminalAPI,
    epoch_ms,
    money,
    quote_price,
)


class InventoryAPI(TerminalAPI, Protocol):
    def orders_get(self) -> Any: ...
    def history_orders_get(self, start: datetime, end: datetime) -> Any: ...
    def history_deals_get(self, start: datetime, end: datetime) -> Any: ...
    def history_orders_total(self, start: datetime, end: datetime) -> Any: ...
    def history_deals_total(self, start: datetime, end: datetime) -> Any: ...


def order(raw: Any) -> OrderEvidence:
    return OrderEvidence(
        ticket=raw.ticket,
        position_id=raw.position_id,
        symbol=raw.symbol,
        type_code=raw.type,
        state_code=raw.state,
        volume_initial=money(raw.volume_initial),
        volume_current=money(raw.volume_current),
        setup_at=epoch_ms(raw.time_setup_msc),
        done_at=epoch_ms(raw.time_done_msc) if raw.time_done_msc else None,
    )


def deal(api: InventoryAPI, raw: Any) -> DealEvidence:
    price = money(raw.price)
    if raw.type in (0, 1) and price != price.quantize(Decimal("0.0000000001")):
        spec = api.symbol_info(raw.symbol)
        if spec is None or spec.name != raw.symbol:
            raise ValueError("Broker deal price precision unavailable")
        price = quote_price(raw.price, spec.digits, spec.point)
    return DealEvidence(
        ticket=raw.ticket,
        order_id=raw.order,
        position_id=raw.position_id,
        symbol=raw.symbol,
        type_code=raw.type,
        entry_code=raw.entry,
        volume=money(raw.volume),
        price=price,
        profit=money(raw.profit),
        commission=money(raw.commission),
        swap=money(raw.swap),
        fee=money(raw.fee),
        occurred_at=epoch_ms(raw.time_msc),
    )


def position(raw: Any) -> PositionEvidence:
    return PositionEvidence(
        ticket=raw.ticket,
        identifier=raw.identifier,
        symbol=raw.symbol,
        type_code=raw.type,
        volume=money(raw.volume),
        opened_at=epoch_ms(raw.time_msc),
    )


def capture(
    api: InventoryAPI,
    profile: ProbeProfile,
    *,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> Inventory:
    end = clock()
    start = end - timedelta(days=1)
    try:
        if api.initialize(profile.terminal_path, timeout=profile.timeout_ms) is not True:
            raise RuntimeError("Inventory initialization failed")

        def identity() -> None:
            a = api.account_info()
            if (
                a is None
                or (a.login, a.server, a.company)
                != (profile.expected_login, profile.expected_server, profile.expected_company)
                or a.trade_mode != api.ACCOUNT_TRADE_MODE_DEMO
            ):
                raise RuntimeError("Inventory demo identity unavailable")

        identity()

        def bounded(rows: Any, cap: int) -> Any:
            if rows is None or len(rows) > cap:
                raise RuntimeError("Inventory source unavailable or oversized")
            return rows

        active = tuple(order(o) for o in bounded(api.orders_get(), 1000))
        positions = tuple(position(p) for p in bounded(api.positions_get(), 1000))
        count_orders = api.history_orders_total(start, end)
        count_deals = api.history_deals_total(start, end)
        if (
            type(count_orders) is not int
            or type(count_deals) is not int
            or not 0 <= count_orders <= 2000
            or not 0 <= count_deals <= 2000
        ):
            raise RuntimeError("History source unavailable or exceeds collection limit")
        orders = tuple(order(o) for o in bounded(api.history_orders_get(start, end), 2000))
        deals = tuple(deal(api, d) for d in bounded(api.history_deals_get(start, end), 2000))
        if (
            type(count_orders) is not int
            or type(count_deals) is not int
            or count_orders != len(orders)
            or count_deals != len(deals)
            or api.history_orders_total(start, end) != count_orders
            or api.history_deals_total(start, end) != count_deals
        ):
            raise RuntimeError("History counts changed or are unavailable")
        after_active = tuple(order(o) for o in bounded(api.orders_get(), 1000))
        after_positions = tuple(position(p) for p in bounded(api.positions_get(), 1000))
        if sorted(active, key=lambda o: o.ticket) != sorted(
            after_active, key=lambda o: o.ticket
        ) or sorted(positions, key=lambda p: p.ticket) != sorted(
            after_positions, key=lambda p: p.ticket
        ):
            raise RuntimeError("Broker inventory changed during collection")
        identity()
        terminal = api.terminal_info()
        if terminal is None or terminal.connected is not True:
            raise RuntimeError("Inventory terminal disconnected")
        return Inventory(
            login=profile.expected_login,
            server=profile.expected_server,
            company=profile.expected_company,
            window_start=start,
            window_end=end,
            captured_at=clock(),
            active_orders=active,
            history_orders=orders,
            deals=deals,
            positions=positions,
        )
    finally:
        api.shutdown()


def deliver(api: InventoryAPI, profile: ProbeProfile, pairing: Pairing, opener: Any) -> None:
    evidence = capture(api, profile)
    now = datetime.now(UTC)
    report = InventoryReport(
        bridge_id=pairing.bridge_id,
        message_id=uuid4(),
        sent_at=now,
        expires_at=now + timedelta(seconds=10),
        payload=evidence,
        signature="0" * 64,
    )
    report = report.model_copy(update={"signature": signature(report, pairing)})
    raw = report.model_dump_json().encode()
    if len(raw) > 1024 * 1024:
        raise ValueError("Inventory message oversized")
    target = pairing.endpoint.removesuffix("/telemetry") + "/inventory"
    with opener.open(
        Request(target, data=raw, headers={"Content-Type": "application/json"}, method="POST"),
        timeout=5,
    ) as response:
        if (
            response.status != 200
            or response.read(1024) != b'{"accepted":true,"execution_eligible":false}'
        ):
            raise RuntimeError("Inventory acknowledgement invalid")
