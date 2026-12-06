"""Audited technical replay only. Financial backtests await risk/news/cost validation."""

import bisect
import hashlib
import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from apps.api.models import (
    AuditRecord,
    HistoricalDataset,
    MarketDataReference,
    Signal,
    StrategyEvaluation,
    StrategyReplay,
    StrategyVersion,
    SystemEvent,
)
from packages.shared_schemas.database import SCHEMA_REVISION
from services.market_data.repository import PostgresHistoricalReader, StoredObservation
from services.market_data.schemas import TIMEFRAMES, Candle, Manifest
from services.market_data.store import verify_artifacts
from services.market_data.validation import session_open
from services.trading_engine.baseline import BaselineScalper, configuration_hash
from services.trading_engine.schemas import (
    CODE_VERSION,
    HYPOTHESIS,
    MANDATORY_RESTRICTIONS,
    STRATEGY_ID,
    BaselineConfig,
    ResearchContext,
)


class ResearchBlocked(ValueError):
    pass


def implementation_hash() -> str:
    root = Path(__file__).resolve().parents[2]
    paths = [
        "services/trading_engine/baseline.py",
        "services/trading_engine/schemas.py",
        "services/trading_engine/research.py",
        "services/market_data/repository.py",
        "services/market_data/schemas.py",
        "services/market_data/validation.py",
    ]
    return hashlib.sha256(
        b"".join(path.encode() + b"\0" + (root / path).read_bytes() for path in paths)
    ).hexdigest()


def check_schema(session: Session) -> None:
    if (
        session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        != SCHEMA_REVISION
    ):
        raise ResearchBlocked("SCHEMA_UPGRADE_REQUIRED")


def register_strategy(session: Session, config: BaselineConfig) -> StrategyVersion:
    fingerprint = configuration_hash(config)
    version = f"{CODE_VERSION}+cfg.{fingerprint[:12]}"
    payload = {
        "parameters": config.model_dump(mode="json"),
        "configuration_sha256": fingerprint,
        "implementation_sha256": implementation_hash(),
        "execution_eligible": False,
        "restrictions": list(MANDATORY_RESTRICTIONS),
    }
    previous = session.scalar(
        select(StrategyVersion).where(
            StrategyVersion.strategy_id == STRATEGY_ID, StrategyVersion.version == version
        )
    )
    if previous is not None:
        if previous.configuration != payload:
            raise ResearchBlocked("STRATEGY_VERSION_CONTENT_MISMATCH_BUMP_CODE_VERSION")
        return previous
    strategy = StrategyVersion(
        strategy_id=STRATEGY_ID,
        version=version,
        hypothesis=HYPOTHESIS,
        configuration=payload,
        validation_status="DRAFT",
    )
    session.add(strategy)
    session.flush()
    session.add(
        AuditRecord(
            actor="local-research-cli",
            action="REGISTER_DRAFT_STRATEGY",
            target=f"strategy:{strategy.id}",
            explanation="Registered unvalidated baseline code/configuration. No activation or execution permission.",
        )
    )
    return strategy


def register_baseline(engine: Engine, config: BaselineConfig) -> int:
    try:
        with Session(engine) as session, session.begin():
            check_schema(session)
            strategy = register_strategy(session, config)
            identifier = strategy.id
        return identifier
    except IntegrityError:
        # Resolve concurrent registration by checking content, not blindly overwriting.
        with Session(engine) as session, session.begin():
            check_schema(session)
            return register_strategy(session, config).id


def replay(
    engine: Engine,
    archive: Path,
    *,
    dataset_id: int,
    config: BaselineConfig,
    start: datetime,
    end: datetime,
    max_decisions: int = 5000,
) -> dict[str, Any]:
    if (
        start.utcoffset() is None
        or end.utcoffset() is None
        or end <= start
        or not 1 <= max_decisions <= 10_000
    ):
        raise ResearchBlocked("INVALID_REPLAY_BOUNDS")
    start, end = start.astimezone(UTC), end.astimezone(UTC)
    with Session(engine) as session:
        check_schema(session)
        dataset = session.get(HistoricalDataset, dataset_id)
        if dataset is None:
            raise ResearchBlocked("DATASET_NOT_FOUND")
        if dataset.validation_status != "ACCEPTED" or not verify_artifacts(dataset, archive):
            raise ResearchBlocked("DATASET_QUARANTINED_OR_ARTIFACT_UNAVAILABLE")
        metadata = Manifest.model_validate(dataset.manifest)
        if metadata.kind != "CANDLES" or metadata.price_basis != "BID_ASK":
            raise ResearchBlocked("PAIRED_CANDLE_DATASET_REQUIRED")
        if (
            metadata.symbol not in config.allowed_symbols
            or metadata.timeframe not in config.allowed_timeframes
        ):
            raise ResearchBlocked("INSTRUMENT_OR_TIMEFRAME_INELIGIBLE")
        if start < metadata.period_start or end > metadata.period_end:
            raise ResearchBlocked("REPLAY_OUTSIDE_DATASET")
        duration = timedelta(seconds=TIMEFRAMES[metadata.timeframe])
        # Decision bounds use the candle-close grid, inclusive at both endpoints.
        at = metadata.period_start + duration
        if at < start:
            at += ((start - at) // duration) * duration
        while at < start:
            at += duration
        times = []
        while at <= end:
            if session_open(at, metadata):
                times.append(at)
            if len(times) > max_decisions:
                raise ResearchBlocked("DECISION_LIMIT_USE_SMALLER_WINDOW")
            at += duration
        if not times:
            raise ResearchBlocked("NO_OPEN_SESSION_DECISION_TIMES")
        identity_payload = {
            "dataset": dataset.identity_sha256,
            "configuration": configuration_hash(config),
            "implementation": implementation_hash(),
            "start": start.isoformat(),
            "end": end.isoformat(),
            "runner_version": "1.0.0",
        }
        identity = hashlib.sha256(json.dumps(identity_payload, sort_keys=True).encode()).hexdigest()
        previous = session.scalar(
            select(StrategyReplay).where(StrategyReplay.identity_sha256 == identity)
        )
        if previous:
            return {"run_id": previous.id, "duplicate": True, **previous.report}
        reader = PostgresHistoricalReader(session, archive)
        history_start = start - duration * config.warmup_bars
        data: list[StoredObservation] = []
        cursor = 0
        while True:
            page = reader.read(
                dataset_id,
                decision_at=end,
                after_sequence=cursor,
                limit=1000,
                observed_since=history_start,
            )
            data.extend(page)
            if len(data) > max_decisions + config.warmup_bars + 1000:
                raise ResearchBlocked("SOURCE_WINDOW_LIMIT")
            if not page:
                break
            cursor = page[-1].sequence
            if len(page) < 1000:
                break
        source_hash = dataset.artifact_sha256
        source_identity = dataset.identity_sha256
    if not data:
        raise ResearchBlocked("NO_OBSERVATIONS_AVAILABLE_BY_REPLAY_END")

    def ready_at(row: StoredObservation) -> datetime:
        if not isinstance(row.observation, Candle):
            raise ResearchBlocked("CANDLE_PROVIDER_CONTRACT_VIOLATION")
        return max(row.observation.available_at, row.observation.closed_at)

    arrivals = sorted(data, key=ready_at)
    strategy = BaselineScalper(config)
    visible: dict[int, Candle] = {}
    ordered: list[int] = []
    arrival = 0
    decisions = []
    for at in times:
        while arrival < len(arrivals) and ready_at(arrivals[arrival]) <= at:
            row = arrivals[arrival]
            assert isinstance(row.observation, Candle)
            visible[row.sequence] = row.observation
            bisect.insort(ordered, row.sequence)
            arrival += 1
        sequences = tuple(ordered[-config.warmup_bars :])
        context = ResearchContext(
            manifest=metadata,
            dataset_identity_sha256=source_identity,
            decision_at=at,
            candles=tuple(visible[sequence] for sequence in sequences),
            sequences=sequences,
        )
        decisions.append((at, sequences, strategy.evaluate(context)))
    counts = Counter(decision.outcome for _, _, decision in decisions)
    report = {
        "status": "TECHNICAL_REPLAY_ONLY",
        "dataset_id": dataset_id,
        "dataset_identity_sha256": source_identity,
        "configuration_sha256": configuration_hash(config),
        "implementation_sha256": implementation_hash(),
        "started_at": start.isoformat(),
        "ended_at": end.isoformat(),
        "evaluated_count": len(decisions),
        "candidate_count": counts["CANDIDATE"],
        "no_setup_count": counts["NO_SETUP"],
        "ineligible_count": counts["INELIGIBLE"],
        "executed_orders": 0,
        "win_rate": None,
        "net_expectancy": None,
        "profit_factor": None,
        "drawdown": None,
        "transaction_costs": "NOT_MODELED: no fills, commissions or slippage simulated; observed candle spread filters candidates only",
        "financial_backtest_status": "BLOCKED_RISK_NEWS_AND_EXECUTION_VALIDATION",
        "execution_eligible": False,
        "restrictions": list(MANDATORY_RESTRICTIONS),
    }
    try:
        with Session(engine, expire_on_commit=False) as session, session.begin():
            check_schema(session)
            registered = register_strategy(session, config)
            run = StrategyReplay(
                identity_sha256=identity,
                dataset_id=dataset_id,
                strategy_version_id=registered.id,
                started_at=start,
                ended_at=end,
                evaluated_count=len(decisions),
                candidate_count=counts["CANDIDATE"],
                no_setup_count=counts["NO_SETUP"],
                ineligible_count=counts["INELIGIBLE"],
                status="TECHNICAL_REPLAY_ONLY",
                report=report,
            )
            session.add(run)
            session.flush()
            for at, sequences, decision in decisions:
                signal = None
                if candidate := decision.signal:
                    reference = MarketDataReference(
                        symbol=metadata.symbol,
                        source=metadata.source,
                        artifact_sha256=source_hash,
                        timeframe=metadata.timeframe,
                        price_basis="BID_ASK",
                        historical=True,
                        completed=True,
                        observed_at=at,
                        available_at=candidate.input_available_at,
                    )
                    # Reference observation is the latest actual candle close, not the decision clock.
                    reference.observed_at = max(
                        visible[s].closed_at for s in candidate.input_sequences
                    )
                    session.add(reference)
                    session.flush()
                    signal = Signal(
                        strategy_version_id=registered.id,
                        model_version_id=None,
                        market_data_reference_id=reference.id,
                        origin_mode="BACKTEST",
                        input_available_at=candidate.input_available_at,
                        symbol=candidate.symbol,
                        direction=candidate.direction,
                        decision_at=at,
                        entry_price=candidate.proposed_entry,
                        stop_loss=candidate.stop_loss,
                        take_profit=candidate.take_profit,
                        explanation=candidate.explanation,
                        reason_codes=list(candidate.reason_codes),
                    )
                    session.add(signal)
                    session.flush()
                session.add(
                    StrategyEvaluation(
                        replay_id=run.id,
                        decision_at=at,
                        outcome=decision.outcome,
                        reason_codes=list(decision.reason_codes),
                        explanation=decision.explanation,
                        indicators=decision.indicators,
                        input_sequences=list(sequences),
                        signal_id=signal.id if signal else None,
                    )
                )
            session.add(
                AuditRecord(
                    actor="local-research-cli",
                    action="TECHNICAL_STRATEGY_REPLAY",
                    target=f"replay:{run.id}",
                    explanation="Technical candidates only. Financial backtest blocked; no order submitted or risk/news clearance granted.",
                )
            )
            session.add(
                SystemEvent(
                    code="STRATEGY_REPLAY_RECORDED",
                    message=f"Research replay {run.id}: {len(decisions)} technical decisions; no execution permission.",
                )
            )
            identifier = run.id
        return {"run_id": identifier, "duplicate": False, **report}
    except IntegrityError:
        with Session(engine) as session:
            previous = session.scalar(
                select(StrategyReplay).where(StrategyReplay.identity_sha256 == identity)
            )
            if previous is None:
                raise
            return {"run_id": previous.id, "duplicate": True, **previous.report}
