from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from services.market_data.schemas import OHLC


@dataclass(frozen=True)
class Exit:
    price: Decimal
    reason: str


def protective_exit(
    side: Literal["BUY", "SELL"],
    executable: OHLC,
    stop: Decimal,
    target: Decimal,
    adverse_slippage: Decimal,
) -> Exit | None:
    if (
        not all(x.is_finite() and x > 0 for x in (stop, target))
        or not adverse_slippage.is_finite()
        or adverse_slippage < 0
    ):
        raise ValueError("Invalid protective prices or costs")
    if (side == "BUY" and stop >= target) or (side == "SELL" and target >= stop):
        raise ValueError("Inverted protective prices")
    # BUY closes against BID, SELL against ASK; callers must supply that actual side.
    if side == "BUY":
        if executable.open <= stop:
            result = Exit(executable.open - adverse_slippage, "STOP_GAP")
        elif executable.open >= target:
            result = Exit(target, "TARGET_AT_OPEN")
        elif executable.low <= stop:
            result = Exit(stop - adverse_slippage, "STOP_FIRST_CONSERVATIVE")
        elif executable.high >= target:
            result = Exit(target, "TARGET")
        else:
            return None
    elif side == "SELL":
        if executable.open >= stop:
            result = Exit(executable.open + adverse_slippage, "STOP_GAP")
        elif executable.open <= target:
            result = Exit(target, "TARGET_AT_OPEN")
        elif executable.high >= stop:
            result = Exit(stop + adverse_slippage, "STOP_FIRST_CONSERVATIVE")
        elif executable.low <= target:
            result = Exit(target, "TARGET")
        else:
            return None
    else:
        raise ValueError("Unsupported side")
    if result.price <= 0:
        raise ValueError("Invalid simulated executable price")
    return result
