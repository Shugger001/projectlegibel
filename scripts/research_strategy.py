"""Register draft baseline code or replay historical technical rules. Never places orders."""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402

from apps.api.config import Settings  # noqa: E402
from services.market_data.store import read_bounded  # noqa: E402
from services.trading_engine.research import ResearchBlocked, register_baseline, replay  # noqa: E402
from services.trading_engine.schemas import BaselineConfig  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=ROOT / "configs/development/baseline_scalper.json"
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--register-only", action="store_true")
    action.add_argument("--dataset", type=int)
    parser.add_argument("--start", type=datetime.fromisoformat)
    parser.add_argument("--end", type=datetime.fromisoformat)
    parser.add_argument("--max-decisions", type=int, default=5000)
    args = parser.parse_args()
    if args.dataset is not None and (args.start is None or args.end is None):
        parser.error("--dataset requires aware --start and --end timestamps")
    engine = None
    try:
        config = BaselineConfig.model_validate_json(read_bounded(args.config, 128 * 1024))
        settings = Settings(_env_file=ROOT / ".env")  # type: ignore[call-arg]
        engine = create_engine(
            settings.database_url.get_secret_value(),
            hide_parameters=True,
            connect_args={"connect_timeout": 2, "options": "-c statement_timeout=15000"},
        )
        if args.register_only:
            identifier = register_baseline(engine, config)
            print(f"Registered draft strategy {identifier}; no activation or execution permission.")
        else:
            result = replay(
                engine,
                ROOT / ".local/market-data",
                dataset_id=args.dataset,
                config=config,
                start=args.start,
                end=args.end,
                max_decisions=args.max_decisions,
            )
            print(json.dumps(result, indent=2))
        return 0
    except ResearchBlocked as exc:
        print(
            f"Research blocked: {exc}. No financial backtest or execution claimed.", file=sys.stderr
        )
        return 2
    except Exception:
        print(
            "Research command failed. Check config, source archive, database and schema. No successful replay claimed.",
            file=sys.stderr,
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
