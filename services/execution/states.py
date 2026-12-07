"""Allowed order-intent states. Dispatch is not a broker fill."""

from typing import Literal

IntentState = Literal[
    "RECORDED",
    "RISK_REJECTED",
    "DISPATCH_BLOCKED",
    "AWAITING_DISPATCH",
    "DISPATCH_REFUSED",
    "DISPATCHED",
    "AMBIGUOUS",
    "RECONCILING",
    "RESOLVED_FILL",
    "RESOLVED_NO_FILL",
    "STILL_AMBIGUOUS",
    "BROKER_ACKNOWLEDGED",
    "FILLED",
    "REJECTED_BY_BROKER",
]

ALLOWED: dict[IntentState | None, frozenset[IntentState]] = {
    None: frozenset({"RECORDED", "RISK_REJECTED", "DISPATCH_BLOCKED", "AWAITING_DISPATCH"}),
    "RECORDED": frozenset({"DISPATCH_BLOCKED", "AWAITING_DISPATCH", "RISK_REJECTED"}),
    "AWAITING_DISPATCH": frozenset({"DISPATCH_REFUSED", "DISPATCHED"}),
    "DISPATCHED": frozenset({"AMBIGUOUS", "BROKER_ACKNOWLEDGED"}),
    "AMBIGUOUS": frozenset({"RECONCILING"}),
    "RECONCILING": frozenset({"RESOLVED_FILL", "RESOLVED_NO_FILL", "STILL_AMBIGUOUS"}),
    "BROKER_ACKNOWLEDGED": frozenset({"FILLED", "REJECTED_BY_BROKER"}),
    "DISPATCH_BLOCKED": frozenset(),
    "DISPATCH_REFUSED": frozenset(),
    "RISK_REJECTED": frozenset(),
    "RESOLVED_FILL": frozenset(),
    "RESOLVED_NO_FILL": frozenset(),
    "STILL_AMBIGUOUS": frozenset(),
    "FILLED": frozenset(),
    "REJECTED_BY_BROKER": frozenset(),
}

TERMINAL = frozenset(
    {
        "DISPATCH_BLOCKED",
        "DISPATCH_REFUSED",
        "RISK_REJECTED",
        "RESOLVED_FILL",
        "RESOLVED_NO_FILL",
        "STILL_AMBIGUOUS",
        "FILLED",
        "REJECTED_BY_BROKER",
    }
)
