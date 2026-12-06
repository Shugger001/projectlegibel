"""Match one MT5 demo position to its opening and closing broker orders."""

from datetime import timedelta

from services.market_data.schemas import StrictModel, UTCStamp
from services.mt5_bridge.inventory import DealEvidence, OrderEvidence


class DemoExport(StrictModel):
    kind: str
    server: str
    company: str
    window_start: UTCStamp
    window_end: UTCStamp
    captured_at: UTCStamp
    orders: tuple[OrderEvidence, ...]
    deals: tuple[DealEvidence, ...]


def verify(export: DemoExport, position_id: int) -> dict[str, object]:
    if export.kind != "MT5_DEMO_DEAL_EXPORT" or not (
        timedelta(0) < export.window_end - export.window_start <= timedelta(days=31)
        and export.window_end <= export.captured_at
    ):
        raise ValueError("Invalid demo export or UTC window")

    orders = {order.ticket: order for order in export.orders}
    if len(orders) != len(export.orders) or len({d.ticket for d in export.deals}) != len(
        export.deals
    ):
        raise ValueError("Duplicate broker ticket")

    fills = sorted(
        (
            deal
            for deal in export.deals
            if deal.position_id == position_id and deal.type_code in (0, 1)
        ),
        key=lambda deal: deal.occurred_at,
    )
    if len(fills) != 2:
        raise ValueError("Expected exactly two trade fills for this position")
    opening, closing = fills
    if not (
        opening.entry_code == 0
        and closing.entry_code == 1
        and opening.type_code != closing.type_code
        and opening.order_id != closing.order_id
        and opening.symbol == closing.symbol
        and opening.volume == closing.volume > 0
        and export.window_start <= opening.occurred_at < closing.occurred_at < export.window_end
    ):
        raise ValueError("Fills do not form a complete opening and closing pair")
    for fill in fills:
        order = orders.get(fill.order_id)
        if order is None or not (
            order.position_id == position_id
            and order.symbol == fill.symbol
            and order.type_code == fill.type_code
            and order.volume_initial == fill.volume
            and order.volume_current == 0
            and order.state_code == 4
            and fill.price > 0
        ):
            raise ValueError(f"Fill {fill.ticket} lacks a matching filled market order")

    return {
        "server": export.server,
        "position_id": position_id,
        "opening": opening.model_dump(mode="json"),
        "closing": closing.model_dump(mode="json"),
    }
