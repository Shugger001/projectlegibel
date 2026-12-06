from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class Window:
    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.start.utcoffset() is None or self.end.utcoffset() is None or self.end <= self.start:
            raise ValueError("Use a positive aware chronological interval")


def chronological_splits(
    start: datetime,
    train_end: datetime,
    validation_end: datetime,
    end: datetime,
    *,
    embargo: timedelta,
) -> dict[str, Window]:
    if embargo < timedelta(0):
        raise ValueError("Embargo cannot be negative")
    return {
        "TRAIN": Window(start, train_end),
        "VALIDATION": Window(train_end + embargo, validation_end),
        "TEST": Window(validation_end + embargo, end),
    }


def walk_forward(
    period: Window,
    *,
    training: timedelta,
    evaluation: timedelta,
    embargo: timedelta,
    step: timedelta,
) -> tuple[tuple[Window, Window], ...]:
    if (
        min(training, evaluation, step) <= timedelta(0)
        or embargo < timedelta(0)
        or step < evaluation
    ):
        raise ValueError("Use positive durations and nonoverlapping evaluation steps")
    result: list[tuple[Window, Window]] = []
    cursor = period.start
    while cursor + training + embargo + evaluation <= period.end:
        if len(result) >= 1000:
            raise ValueError("Walk-forward plan exceeds 1000 windows")
        fit = Window(cursor, cursor + training)
        test = Window(fit.end + embargo, fit.end + embargo + evaluation)
        result.append((fit, test))
        cursor += step
    return tuple(result)
