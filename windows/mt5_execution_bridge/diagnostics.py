"""Safe operator diagnostics: fixed codes and field names, never account values."""

from pydantic import ValidationError

from windows.mt5_execution_bridge.reader import StaleBrokerQuote

REASONS = {
    "Terminal initialization failed": "TERMINAL_INITIALIZATION_FAILED",
    "Expected demo account identity is not established": "DEMO_IDENTITY_UNAVAILABLE",
    "Requested exact broker symbol is unavailable or not selected": "SYMBOL_UNAVAILABLE",
    "Position observation unavailable or oversized": "POSITIONS_UNAVAILABLE",
    "Terminal disconnected": "TERMINAL_DISCONNECTED",
    "Probe clock moved backwards": "CLOCK_MOVED_BACKWARDS",
    "Probe collection exceeded freshness limit": "COLLECTION_TOO_SLOW",
    "Broker quote timestamp is in the future": "FUTURE_QUOTE_TIMESTAMP",
}


def reason(exc: Exception) -> str:
    if isinstance(exc, StaleBrokerQuote):
        return "BROKER_QUOTE_TOO_OLD"
    if isinstance(exc, ValidationError):
        # Locations are schema-defined; omit input, context and exception text.
        roots = sorted(
            {
                str(error["loc"][0])
                for error in exc.errors()
                if error["loc"] and isinstance(error["loc"][0], str)
            }
        )
        allowed = {
            "account",
            "currency",
            "balance",
            "equity",
            "free_margin",
            "quotes",
            "specifications",
            "positions",
            "captured_at",
            "terminal_build",
            "package_version",
            "terminal_trade_allowed",
            "terminal_tradeapi_disabled",
        }
        fields = [root for root in roots if root in allowed]
        return "TERMINAL_DATA_INVALID" + (":" + ",".join(fields) if fields else "")
    if type(exc) is RuntimeError:
        return REASONS.get(str(exc), "TERMINAL_READ_FAILED")
    return "TERMINAL_DATA_OR_READ_FAILED"
