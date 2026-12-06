"""A strategy returns a decision; it has no execution authority."""

from typing import Protocol, TypeVar

Context = TypeVar("Context", contravariant=True)
Decision = TypeVar("Decision", covariant=True)


class Strategy(Protocol[Context, Decision]):
    def evaluate(self, context: Context) -> Decision: ...
