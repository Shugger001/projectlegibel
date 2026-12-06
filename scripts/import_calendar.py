"""Import a permitted local calendar snapshot; no automated retrieval or trading clearance."""

import argparse
import json
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402

from apps.api.config import Settings  # noqa: E402
from services.market_data.store import read_bounded  # noqa: E402
from services.news.storage import import_snapshot  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--source", required=True)
    args = parser.parse_args()
    engine = None
    try:
        raw = read_bounded(args.snapshot, 10 * 1024 * 1024)
        settings = Settings(_env_file=ROOT / ".env")  # type: ignore[call-arg]
        engine = create_engine(settings.database_url.get_secret_value(), hide_parameters=True)
        result = import_snapshot(
            engine,
            source=args.source,
            raw=raw,
            expected_sha256=args.sha256,
            archive=ROOT / ".local/calendar",
            now=datetime.now(UTC),
        )
        print(json.dumps({**asdict(result), "execution_eligible": False}))
        return 0 if result.status == "ACCEPTED" else 2
    except Exception as exc:
        print(
            f"Calendar import failed ({type(exc).__name__}); no successful import or trading clearance claimed.",
            file=sys.stderr,
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
