"""Pure state transitions. Blind resubmission is never an allowed edge."""

from services.execution.states import ALLOWED, IntentState


class IllegalTransition(ValueError):
    def __init__(self, current: IntentState | None, target: IntentState) -> None:
        super().__init__(f"{current} cannot move to {target}")
        self.current = current
        self.target = target


def advance(current: IntentState | None, target: IntentState) -> IntentState:
    if target not in ALLOWED.get(current, frozenset()):
        raise IllegalTransition(current, target)
    return target


def stored(value: str) -> IntentState:
    for key in ALLOWED:
        if key == value:
            return key
    raise ValueError(f"Unknown intent state {value}")
