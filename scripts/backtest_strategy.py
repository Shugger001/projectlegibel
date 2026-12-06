"""Save a fail-closed historical simulation report. No default risk/news clearance."""

import argparse
import hashlib
import json
import sys
from dataclasses import asdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from apps.api.config import Settings  # noqa: E402
from apps.api.models import HistoricalDataset  # noqa: E402
from services.backtesting.accounting import ContractEconomics  # noqa: E402
from services.backtesting.evidence import load_evidence  # noqa: E402
from services.backtesting.experiments import ExperimentCase, ExperimentPlan, execute_plan  # noqa: E402
from services.backtesting.reports import save_report  # noqa: E402
from services.backtesting.risk import CentralRiskGate  # noqa: E402
from services.backtesting.simulation import SimulationReport, simulate  # noqa: E402
from services.backtesting.storage import check_holdout, holdout_key, persist_case  # noqa: E402
from services.backtesting.validation import Window  # noqa: E402
from services.machine_learning.inference import load_frozen_filter  # noqa: E402
from services.market_data.repository import PostgresHistoricalReader  # noqa: E402
from services.market_data.schemas import TIMEFRAMES, Candle, Manifest  # noqa: E402
from services.market_data.store import read_bounded  # noqa: E402
from services.risk_engine.schemas import RiskConfig  # noqa: E402
from services.trading_engine.baseline import configuration_hash  # noqa: E402
from services.trading_engine.research import implementation_hash, register_baseline  # noqa: E402
from services.trading_engine.schemas import BaselineConfig  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=int, required=True)
    parser.add_argument("--start", type=datetime.fromisoformat, required=True)
    parser.add_argument("--end", type=datetime.fromisoformat, required=True)
    parser.add_argument(
        "--config", type=Path, default=ROOT / "configs/development/baseline_scalper.json"
    )
    parser.add_argument("--economics", type=Path, required=True)
    parser.add_argument("--initial-balance", type=Decimal, required=True)
    parser.add_argument("--slippage", type=Decimal, required=True, help="Price units per side")
    parser.add_argument("--evidence", type=Path, help="Optional local historical evidence archive")
    parser.add_argument("--evidence-sha256", help="Required exact archive content hash")
    parser.add_argument("--plan", type=Path, help="Chronological and walk-forward experiment plan")
    parser.add_argument(
        "--release-test", action="store_true", help="Release the frozen final held-out test"
    )
    parser.add_argument(
        "--model",
        type=Path,
        help="Optional frozen DRAFT model artifact for paired offline comparison",
    )
    parser.add_argument("--model-sha256", help="Exact model artifact hash")
    args = parser.parse_args()
    if (args.model is None) != (args.model_sha256 is None):
        parser.error("--model and --model-sha256 must be supplied together")
    if args.release_test and args.plan is None:
        parser.error("--release-test requires --plan")
    if (args.evidence is None) != (args.evidence_sha256 is None):
        parser.error("--evidence and --evidence-sha256 must be supplied together")
    engine = None
    try:
        window = Window(args.start, args.end)
        config = BaselineConfig.model_validate_json(read_bounded(args.config, 128 * 1024))
        raw = json.loads(read_bounded(args.economics, 128 * 1024))
        for key in (
            "tick_size",
            "account_value_per_tick_per_lot",
            "commission_per_lot_per_side",
            "fixed_fee_per_side",
        ):
            if not isinstance(raw.get(key), str):
                raise ValueError("Economics amounts must be decimal strings")
            raw[key] = Decimal(raw[key])
        economics = ContractEconomics(**raw)
        plan = (
            ExperimentPlan.model_validate_json(read_bounded(args.plan, 128 * 1024))
            if args.plan
            else None
        )
        config_sha = configuration_hash(config)
        implementation_parts = [implementation_hash()]
        implementation_parts.extend(
            hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted((ROOT / "services/backtesting").glob("*.py"))
        )
        if args.model:
            implementation_parts.extend(
                hashlib.sha256((ROOT / "services/machine_learning" / name).read_bytes()).hexdigest()
                for name in ("inference.py", "model.py", "research.py")
            )
        implementation_sha = hashlib.sha256("|".join(implementation_parts).encode()).hexdigest()
        if args.model_sha256:
            implementation_sha = hashlib.sha256(
                (implementation_sha + args.model_sha256).encode()
            ).hexdigest()
        if plan is not None and (
            plan.start != window.start
            or plan.end != window.end
            or plan.selected_configuration_sha256 != config_sha
        ):
            raise ValueError("Plan range or frozen configuration mismatch")
        settings = Settings(_env_file=ROOT / ".env")  # type: ignore[call-arg]
        engine = create_engine(settings.database_url.get_secret_value(), hide_parameters=True)
        strategy_id = register_baseline(engine, config)
        with Session(engine) as session:
            dataset = session.get(HistoricalDataset, args.dataset)
            if dataset is None or dataset.validation_status != "ACCEPTED":
                raise ValueError("Accepted dataset required")
            manifest = Manifest.model_validate(dataset.manifest)
            reader = PostgresHistoricalReader(session, ROOT / ".local/market-data")
            bars: list[Candle] = []
            cursor = 0
            while True:
                batch = reader.read(
                    args.dataset, decision_at=window.end, after_sequence=cursor, limit=1000
                )
                if not batch:
                    break
                for item in batch:
                    if not isinstance(item.observation, Candle):
                        raise ValueError("Candles required")
                    bars.append(item.observation)
                if len(bars) > 10000:
                    raise ValueError("Maximum 10000 candles per experiment")
                cursor = batch[-1].sequence
            # Identity is read from verified archived artifacts, never caller-supplied.
            identity = dataset.identity_sha256
            source = (
                load_evidence(
                    args.evidence, expected_sha256=args.evidence_sha256, dataset_identity=identity
                )
                if args.evidence
                else None
            )
            if (
                plan is not None
                and plan.holding_horizon_seconds
                < config.maximum_holding_bars * TIMEFRAMES[manifest.timeframe or ""]
            ):
                raise ValueError("Plan understates strategy holding horizon")
            model_filter = (
                load_frozen_filter(
                    args.model, expected_sha256=args.model_sha256, dataset_identity=identity
                )
                if args.model
                else None
            )
            final_key = holdout_key(identity, plan.splits()["TEST"]) if plan else None
            if args.release_test and final_key is not None:
                check_holdout(
                    session,
                    key=final_key,
                    configuration_sha256=config_sha,
                    implementation_sha256=implementation_sha,
                )

            def run_case(
                case_window: Window, multiplier: Decimal, filtered: bool = False
            ) -> SimulationReport:
                if filtered and model_filter is not None:
                    model_filter.validate_window(case_window)
                case_slippage = args.slippage * multiplier
                gate = (
                    CentralRiskGate(
                        source, economics=economics, slippage=case_slippage, config=RiskConfig()
                    )
                    if source
                    else None
                )
                return simulate(
                    manifest=manifest,
                    dataset_identity=identity,
                    candles=tuple(bars),
                    config=config,
                    window=case_window,
                    economics=economics,
                    initial_balance=args.initial_balance,
                    slippage=case_slippage,
                    gate=gate,
                    candidate_filter=model_filter if filtered else None,
                )

            def runner(case_window: Window, multiplier: Decimal) -> SimulationReport:
                return run_case(case_window, multiplier)

            cases = (
                execute_plan(plan, runner, release_test=args.release_test)
                if plan
                else (
                    ExperimentCase(
                        "VALIDATION", "VALIDATION", window, Decimal(1), runner(window, Decimal(1))
                    ),
                )
            )
            if model_filter is not None:
                comparisons = tuple(
                    ExperimentCase(
                        "MODEL_FILTERED_" + case.label,
                        case.split,
                        case.window,
                        case.slippage_multiplier,
                        run_case(case.window, case.slippage_multiplier, True),
                    )
                    for case in cases
                )
                cases = (*cases, *comparisons)
            records = []
            for case in cases:
                inputs = {
                    "dataset_identity": identity,
                    "config": config,
                    "configuration_sha256": config_sha,
                    "implementation_sha256": implementation_sha,
                    "window": asdict(case.window),
                    "economics": asdict(economics),
                    "initial_balance": args.initial_balance,
                    "slippage": args.slippage * case.slippage_multiplier,
                    "historical_evidence_sha256": source.sha256 if source else None,
                    "plan": plan,
                    "case": case.label,
                    "model_artifact_sha256": model_filter.model_sha256
                    if model_filter is not None and case.label.startswith("MODEL_FILTERED_")
                    else None,
                }
                path = save_report(ROOT / ".local/backtests", case.result, inputs=inputs)
                run_id = persist_case(
                    session,
                    strategy_id=strategy_id,
                    dataset_identity=identity,
                    case=case,
                    artifact_sha256=path.stem,
                    inputs=inputs,
                    holdout=final_key if case.split == "TEST" else None,
                )
                records.append(
                    {
                        "run_id": run_id,
                        "case": case.label,
                        "model_artifact_sha256": model_filter.model_sha256
                        if model_filter is not None and case.label.startswith("MODEL_FILTERED_")
                        else None,
                        "status": case.result.status,
                        "report": str(path),
                    }
                )
            session.commit()
        print(
            json.dumps(
                {
                    "experiments": records,
                    "test_released": args.release_test,
                    "execution_eligible": False,
                }
            )
        )
        return 2  # Research-only artifacts never claim a validated completed experiment.
    except Exception as exc:
        print(
            f"Backtest unavailable ({type(exc).__name__}); no completed experiment claimed.",
            file=sys.stderr,
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
