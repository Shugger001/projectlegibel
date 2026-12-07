"""Record or refuse a persisted trade intent. Never contacts a broker."""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402

from apps.api.config import Settings  # noqa: E402
from services.execution.intents import record_intent, refuse_dispatch  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["record", "refuse"])
    parser.add_argument("--command-id", required=True, type=UUID)
    parser.add_argument("--runtime-mode", default="LIVE_LOCKED")
    args = parser.parse_args()
    engine = None
    try:
        settings = Settings(_env_file=ROOT / ".env")  # type: ignore[call-arg]
        engine = create_engine(
            settings.database_url.get_secret_value(),
            hide_parameters=True,
            connect_args={"connect_timeout": 2, "options": "-c statement_timeout=15000"},
        )
        now = datetime.now(UTC)
        if args.action == "record":
            result = record_intent(
                engine, args.command_id, runtime_mode=args.runtime_mode, now=now
            )
        else:
            result = refuse_dispatch(engine, args.command_id, now=now)
        print(json.dumps(result, indent=2))
        return 2
    except Exception as exc:
        print(
            f"Execution intent unavailable ({type(exc).__name__}); no order was sent.",
            file=sys.stderr,
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
