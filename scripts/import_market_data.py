"""Local-only historical import; never downloads data or submits an order."""

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402

from apps.api.config import Settings  # noqa: E402
from services.market_data.store import import_dataset, load_manifest, read_bounded  # noqa: E402
from services.market_data.validation import validate  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate without a database, archive, or persisted changes",
    )
    args = parser.parse_args()
    engine = None
    try:
        manifest = load_manifest(args.manifest)
        raw = read_bounded(args.csv)
        if args.validate_only:
            report, _ = validate(raw, manifest, now=datetime.now(UTC))
            print("Validation only; no persistence; historical only; live eligible=false")
            print(report.model_dump_json(indent=2))
            return 0 if report.status == "ACCEPTED" else 2
        config = Settings(_env_file=ROOT / ".env")  # type: ignore[call-arg]
        engine = create_engine(
            config.database_url.get_secret_value(),
            hide_parameters=True,
            connect_args={"connect_timeout": 2, "options": "-c statement_timeout=15000"},
        )
        result = import_dataset(
            engine,
            raw=raw,
            manifest=manifest,
            archive=ROOT / ".local/market-data",
            now=datetime.now(UTC),
        )
        print(
            f"Dataset {result.dataset_id}: {result.report.status}; duplicate={result.duplicate}; historical only; live eligible=false"
        )
        print(result.report.model_dump_json(indent=2))
        return 0 if result.report.status == "ACCEPTED" else 2
    except Exception:
        print(
            "Import failed. Check file contracts, manifest, database and migrations. No successful import is claimed.",
            file=sys.stderr,
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
