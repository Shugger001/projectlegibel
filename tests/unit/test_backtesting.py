from datetime import timedelta
from decimal import Decimal as D

import pytest

from services.backtesting.execution import protective_exit
from services.backtesting.validation import Window, chronological_splits, walk_forward
from services.market_data.schemas import OHLC
from tests.market_helpers import START


def test_splits_embargo_and_nonoverlapping_walk_forward() -> None:
    parts = chronological_splits(
        START,
        START + timedelta(days=10),
        START + timedelta(days=15),
        START + timedelta(days=20),
        embargo=timedelta(hours=1),
    )
    assert parts["TRAIN"].end < parts["VALIDATION"].start
    assert parts["VALIDATION"].end < parts["TEST"].start
    folds = walk_forward(
        Window(START, START + timedelta(days=20)),
        training=timedelta(days=5),
        evaluation=timedelta(days=2),
        embargo=timedelta(hours=1),
        step=timedelta(days=2),
    )
    assert folds and all(a.end < b.start for a, b in folds)
    assert all(left[1].end <= right[1].start for left, right in zip(folds, folds[1:]))


def test_invalid_intervals_rejected() -> None:
    with pytest.raises(ValueError):
        Window(START, START)
    with pytest.raises(ValueError):
        chronological_splits(
            START,
            START + timedelta(days=10),
            START + timedelta(days=5),
            START + timedelta(days=20),
            embargo=timedelta(0),
        )


@pytest.mark.parametrize("side,stop,target", [("BUY", "1.0", "1.2"), ("SELL", "1.2", "1.0")])
def test_ambiguous_intrabar_exit_uses_stop(side, stop, target) -> None:
    bar = OHLC(open=D("1.1"), high=D("1.3"), low=D(".9"), close=D("1.1"))
    result = protective_exit(side, bar, D(stop), D(target), D(".001"))
    assert result.reason == "STOP_FIRST_CONSERVATIVE"
    assert result.price == (D(".999") if side == "BUY" else D("1.201"))


def test_gap_does_not_fill_at_requested_stop() -> None:
    bar = OHLC(open=D(".95"), high=D("1.1"), low=D(".94"), close=D("1.05"))
    result = protective_exit("BUY", bar, D("1.0"), D("1.2"), D(".001"))
    assert result.price == D(".949") and result.reason == "STOP_GAP"
