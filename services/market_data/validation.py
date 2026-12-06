"""Deterministic historical validation and independent decision-time freshness checks."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from services.market_data.providers import CSVProvider, HistoricalProvider, ProviderError
from services.market_data.schemas import TIMEFRAMES, Candle, Issue, Manifest, Tick, ValidationReport

MAX_REPORTED_ISSUES = 100
MAX_EXPECTED_CANDLES = 600_000


def session_open(at: datetime, manifest: Manifest) -> bool:
    if any(c.start <= at < c.end for c in manifest.scheduled_closures):
        return False
    local = at.astimezone(ZoneInfo(manifest.session_timezone))
    minute = local.hour * 60 + local.minute
    return any(
        w.weekday == local.weekday() and w.start_minute <= minute < w.end_minute
        for w in manifest.sessions
    )


def interval_open(start: datetime, end: datetime, manifest: Manifest) -> bool:
    # Check each minute and the last microsecond so partial-session/holiday candles cannot pass.
    if any(closure.start < end and closure.end > start for closure in manifest.scheduled_closures):
        return False
    at = start
    while at < end:
        if not session_open(at, manifest):
            return False
        at += timedelta(minutes=1)
    return session_open(end - timedelta(microseconds=1), manifest)


def validate(
    raw: bytes, manifest: Manifest, *, now: datetime, provider: HistoricalProvider | None = None
) -> tuple[ValidationReport, list[Candle | Tick]]:
    if now.utcoffset() is None:
        raise ValueError("Validation clock must be timezone aware")
    now = now.astimezone(UTC)
    issues: list[Issue] = []
    error_count = 0

    def issue(code: str, explanation: str, row: int | None = None) -> None:
        nonlocal error_count
        error_count += 1
        if len(issues) < MAX_REPORTED_ISSUES:
            issues.append(Issue(code=code, explanation=explanation, row=row))

    if manifest.retrieved_at > now:
        issue("RETRIEVAL_IN_FUTURE", "Retrieval time is later than the validation clock.")
    if manifest.period_end > manifest.retrieved_at:
        issue("PERIOD_AFTER_RETRIEVAL", "Historical interval ends after retrieval.")
    observations: list[Candle | Tick] = []
    try:
        for parsed in (provider or CSVProvider()).observations(raw, manifest):
            observations.append(parsed)
    except ProviderError as exc:
        issue(exc.code, "CSV input failed the strict historical-data contract.", exc.row)
    except Exception:
        # Unknown provider failures must not produce a valid empty dataset.
        issue("PROVIDER_FAILURE", "Historical provider failed.")
    if not observations:
        issue("NO_OBSERVATIONS", "No complete observations were read.")
    previous: datetime | None = None
    previous_price: Decimal | None = None
    previous_by_basis: dict[str, Decimal] = {}
    seen: set[datetime] = set()
    for row, observation in enumerate(observations, 2):
        at = observation.opened_at if isinstance(observation, Candle) else observation.observed_at
        if at in seen:
            issue("DUPLICATE_TIMESTAMP", "Timestamp already appears in this dataset.", row)
        seen.add(at)
        if previous is not None and at <= previous:
            issue("TIMESTAMPS_NOT_INCREASING", "Input must already be strictly ordered.", row)
        if not manifest.period_start <= at < manifest.period_end:
            issue("OUTSIDE_DECLARED_PERIOD", "Observation lies outside the declared interval.", row)
        if observation.available_at > manifest.retrieved_at or observation.available_at > now:
            issue(
                "AVAILABILITY_IN_FUTURE",
                "Observation was unavailable at retrieval or validation.",
                row,
            )
        if (
            manifest.availability_basis == "CONSERVATIVE_EXPORT_TIME"
            and observation.available_at != manifest.retrieved_at
        ):
            issue(
                "EXPORT_AVAILABILITY_MISMATCH",
                "Conservative export availability must equal retrieval time.",
                row,
            )
        if isinstance(observation, Candle):
            if manifest.kind != "CANDLES":
                issue(
                    "PROVIDER_KIND_MISMATCH", "Provider returned a candle for tick metadata.", row
                )
            duration_seconds = TIMEFRAMES[manifest.timeframe or "M1"]
            if observation.closed_at - observation.opened_at != timedelta(seconds=duration_seconds):
                issue(
                    "CANDLE_DURATION_MISMATCH",
                    "Candle duration differs from its declared timeframe.",
                    row,
                )
            if (at - manifest.period_start).total_seconds() % duration_seconds:
                issue(
                    "CANDLE_ALIGNMENT_INVALID",
                    "Candle is not aligned to the declared interval grid.",
                    row,
                )
            if observation.closed_at > manifest.period_end:
                issue("CANDLE_BEYOND_PERIOD", "Candle closes after the declared interval.", row)
            if not observation.completed:
                issue(
                    "INCOMPLETE_CANDLE",
                    "Incomplete candles cannot enter accepted historical research.",
                    row,
                )
            expected_bases = (
                {"bid", "ask"}
                if manifest.price_basis == "BID_ASK"
                else {manifest.price_basis.lower()}
            )
            actual_bases = {
                name for name in ("bid", "ask", "mid") if getattr(observation, name) is not None
            }
            if expected_bases != actual_bases:
                issue(
                    "PRICE_BASIS_MISMATCH", "Provider prices do not match the declared basis.", row
                )
            if not interval_open(at, observation.closed_at, manifest):
                issue(
                    "OUTSIDE_SESSION", "Candle overlaps a closed session or declared closure.", row
                )
            selected = observation.bid or observation.ask or observation.mid
            assert selected is not None
            price = selected.close
            for basis in actual_bases:
                ohlc = getattr(observation, basis)
                reference_price = previous_by_basis.get(basis, ohlc.open)
                if any(
                    abs(getattr(ohlc, field) - reference_price) / reference_price
                    > manifest.policy.max_relative_price_jump
                    for field in ("open", "high", "low", "close")
                ):
                    issue("PRICE_OUTLIER", "OHLC prices exceed the declared jump policy.", row)
                previous_by_basis[basis] = ohlc.close
            spread = (
                max(
                    (observation.ask.open - observation.bid.open) / observation.bid.open,
                    (observation.ask.close - observation.bid.close) / observation.bid.close,
                )
                if observation.bid and observation.ask
                else None
            )
        else:
            if manifest.kind != "TICKS":
                issue(
                    "PROVIDER_KIND_MISMATCH", "Provider returned a tick for candle metadata.", row
                )
            if not session_open(at, manifest):
                issue("OUTSIDE_SESSION", "Tick lies outside the declared trading sessions.", row)
            if (
                previous is not None
                and manifest.period_start <= previous < at < manifest.period_end
                and (at - previous).total_seconds() > manifest.policy.max_tick_gap_seconds
            ):
                # A gap is accepted only when every intervening minute is explicitly closed.
                cursor = previous + timedelta(seconds=manifest.policy.max_tick_gap_seconds)
                while cursor < at:
                    if session_open(cursor, manifest):
                        issue(
                            "TICK_GAP",
                            "Tick silence exceeds the declared policy in an open session.",
                            row,
                        )
                        break
                    cursor += timedelta(seconds=min(60, manifest.policy.max_tick_gap_seconds))
            price = observation.bid
            spread = (observation.ask - observation.bid) / observation.bid
        if (
            isinstance(observation, Tick)
            and previous_price is not None
            and abs(price - previous_price) / previous_price
            > manifest.policy.max_relative_price_jump
        ):
            issue(
                "PRICE_OUTLIER",
                "Consecutive reference prices exceed the declared jump policy.",
                row,
            )
        if spread is not None and spread > manifest.policy.max_relative_spread:
            issue("SPREAD_OUTLIER", "Observed spread exceeds the declared research policy.", row)
        previous, previous_price = at, price
    expected: int | None = None
    missing = 0
    closed = 0
    if manifest.kind == "CANDLES":
        duration = timedelta(seconds=TIMEFRAMES[manifest.timeframe or "M1"])
        possible = int((manifest.period_end - manifest.period_start) / duration)
        if (
            manifest.period_start + possible * duration != manifest.period_end
            or possible > MAX_EXPECTED_CANDLES
        ):
            issue(
                "DECLARED_GRID_INVALID",
                "Declared period must be aligned and within the interval-count bound.",
            )
        else:
            expected = 0
            at = manifest.period_start
            while at < manifest.period_end:
                if interval_open(at, at + duration, manifest):
                    expected += 1
                    if at not in seen:
                        missing += 1
                else:
                    closed += 1
                at += duration
            if missing:
                issue(
                    "MISSING_OBSERVATIONS",
                    f"Missing {missing} expected candles, including interval boundaries.",
                )
    elif observations and isinstance(observations[0], Tick) and isinstance(observations[-1], Tick):
        first = observations[0]
        last = observations[-1]
        if (
            first.observed_at - manifest.period_start
        ).total_seconds() > manifest.policy.max_tick_gap_seconds or (
            manifest.period_end - last.observed_at
        ).total_seconds() > manifest.policy.max_tick_gap_seconds:
            issue(
                "TICK_BOUNDARY_GAP",
                "Tick coverage does not reach the declared interval boundaries.",
            )
    return ValidationReport(
        status="REJECTED" if error_count else "ACCEPTED",
        row_count=len(observations),
        error_count=error_count,
        issues=tuple(issues),
        issues_truncated=error_count > len(issues),
        expected_candles=expected,
        missing_observations=missing,
        scheduled_closed_intervals=closed,
        checked_at=now,
        execution_price_coverage="BID_ASK"
        if manifest.price_basis == "BID_ASK"
        else "RESEARCH_ONLY",
    ), observations


def quote_restrictions(
    quote: Tick | None, *, decision_at: datetime, max_age_seconds: int
) -> tuple[str, ...]:
    if decision_at.utcoffset() is None or max_age_seconds < 1:
        raise ValueError("Use an aware decision timestamp and positive age threshold")
    if quote is None:
        return ("QUOTE_MISSING",)
    reasons = []
    if quote.observed_at > decision_at or quote.available_at > decision_at:
        reasons.append("QUOTE_NOT_YET_AVAILABLE")
    if (decision_at - quote.observed_at).total_seconds() > max_age_seconds:
        reasons.append("QUOTE_STALE")
    return tuple(reasons)
