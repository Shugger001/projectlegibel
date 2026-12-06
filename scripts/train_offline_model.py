"""Train a DRAFT offline model from explicitly reviewed candidate outcomes."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402

from apps.api.config import Settings  # noqa: E402
from services.machine_learning.artifacts import train_archive  # noqa: E402
from services.machine_learning.studies import run_study  # noqa: E402
from services.machine_learning.walk_forward import ModelWalkPlan  # noqa: E402
from services.market_data.store import read_bounded  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output", type=Path, default=ROOT / ".local/models")
    parser.add_argument(
        "--walk-plan", type=Path, help="Development-only rolling model evaluation plan"
    )
    parser.add_argument(
        "--release-test",
        action="store_true",
        help="Explicitly reserve and evaluate the frozen final test",
    )
    args = parser.parse_args()
    if not args.walk_plan and not args.release_test:
        parser.error(
            "Single-model training requires --release-test; use --walk-plan for development-only research"
        )
    if args.walk_plan and args.release_test:
        parser.error("Walk-forward development must not release the final test")
    engine = None
    try:
        plan = (
            ModelWalkPlan.model_validate_json(read_bounded(args.walk_plan, 128 * 1024))
            if args.walk_plan
            else None
        )
        study_id = None
        if plan is not None:
            path = train_archive(
                args.samples, expected_sha256=args.sha256, output=args.output, walk_plan=plan
            )
        else:
            settings = Settings(_env_file=ROOT / ".env")  # type: ignore[call-arg]
            engine = create_engine(settings.database_url.get_secret_value(), hide_parameters=True)
            study_id, path = run_study(
                engine, source=args.samples, expected_sha256=args.sha256, output=args.output
            )
        print(
            json.dumps(
                {
                    "status": "DRAFT_WALK_FORWARD_RESEARCH" if plan else "DRAFT_OFFLINE_MODEL",
                    "artifact": str(path),
                    "study_id": study_id,
                    "execution_eligible": False,
                }
            )
        )
        return 0
    except Exception as exc:
        print(
            f"Offline training unavailable ({type(exc).__name__}); no model approved.",
            file=sys.stderr,
        )
        return 1

    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
