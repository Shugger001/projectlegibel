"""Research filters can reject candidates; they never grant risk or execution authority."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from services.trading_engine.schemas import ResearchContext, ResearchSignal


@dataclass(frozen=True)
class FilterDecision:
    decision_at: datetime
    accepted: bool
    score: float | None
    reason_codes: tuple[str, ...]
    model_sha256: str
    execution_eligible: bool = False


class CandidateFilter(Protocol):
    @property
    def model_sha256(self) -> str: ...

    def evaluate(self, context: ResearchContext, signal: ResearchSignal) -> FilterDecision: ...
