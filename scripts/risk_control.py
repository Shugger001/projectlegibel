"""Audited local emergency stop. No resume or close-position operation exists."""

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402

from apps.api.config import Settings  # noqa: E402
from services.risk_engine.service import engage_stop  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["engage"])
    parser.add_argument("--reason", required=True)
    args = parser.parse_args()
    engine = None
    try:
        settings = Settings(_env_file=ROOT / ".env")  # type: ignore[call-arg]
        engine = create_engine(
            settings.database_url.get_secret_value(),
            hide_parameters=True,
            connect_args={"connect_timeout": 2, "options": "-c statement_timeout=2000"},
        )
        generation = engage_stop(engine, reason=args.reason, now=datetime.now(UTC))
        print(
            f"Emergency stop engaged; generation={generation}. New entries blocked. Existing positions are not closed."
        )
        return 0
    except Exception:
        print(
            "Stop state could not be persisted. Do not assume the command succeeded. Database failure independently blocks risk approval.",
            file=sys.stderr,
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
