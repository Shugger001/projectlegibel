"""Export unreviewed training candidates from verified conditional experiment artifacts."""

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from apps.api.config import Settings  # noqa: E402
from apps.api.dashboard import require_schema  # noqa: E402
from apps.api.models import BacktestRun, HistoricalDataset  # noqa: E402
from services.machine_learning.artifacts import ReviewedArchive, ReviewedSample  # noqa: E402
from services.machine_learning.export import export_samples  # noqa: E402
from services.market_data.repository import PostgresHistoricalReader  # noqa: E402
from services.market_data.schemas import Candle, Manifest  # noqa: E402
from services.market_data.store import read_bounded  # noqa: E402
from services.trading_engine.schemas import BaselineConfig, ResearchContext, ResearchSignal  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=int, action="append", required=True)
    parser.add_argument("--splits", type=Path, required=True, help="Six UTC split boundary fields")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if len(args.run) > 100 or len(set(args.run)) != len(args.run):
        parser.error("Use 1 to 100 unique run IDs")
    engine = None
    try:
        boundaries = json.loads(read_bounded(args.splits, 128 * 1024))
        expected = {
            f"{split}_{edge}"
            for split in ("train", "validation", "test")
            for edge in ("start", "end")
        }
        if set(boundaries) != expected:
            raise ValueError("Provide exactly the six split boundaries")
        settings = Settings(_env_file=ROOT / ".env")  # type: ignore[call-arg]
        engine = create_engine(settings.database_url.get_secret_value(), hide_parameters=True)
        all_samples: list[ReviewedSample] = []
        scopes = set()
        hashes = []
        split_members: list[tuple[str, str]] = []
        with Session(engine) as session:
            require_schema(session)
            for run_id in args.run:
                row = session.get(BacktestRun, run_id)
                if (
                    row is None
                    or row.status != "CONDITIONAL_RESEARCH"
                    or row.model_version_id is not None
                ):
                    raise ValueError("Only conditional rule-only research runs can supply outcomes")
                stored = row.configuration
                if (
                    stored.get("research_only") is not True
                    or stored.get("execution_eligible") is not False
                ):
                    raise ValueError("Unrecognized research record")
                identity = stored.get("artifact_sha256", "")
                if len(identity) != 64 or any(c not in "0123456789abcdef" for c in identity):
                    raise ValueError("Invalid artifact identity")
                path = ROOT / ".local/backtests" / f"{identity}.json"
                payload = json.loads(read_bounded(path, 25 * 1024 * 1024))
                if payload["report"] != stored.get("report") or payload["inputs"] != stored.get(
                    "inputs"
                ):
                    raise ValueError("Database and immutable artifact disagree")
                inputs = payload["inputs"]
                if inputs.get("model_artifact_sha256") or payload["report"].get("model_decisions"):
                    raise ValueError("Model-filtered runs cannot supply rule-only training labels")
                scopes.add(
                    json.dumps(
                        {
                            k: inputs[k]
                            for k in (
                                "dataset_identity",
                                "configuration_sha256",
                                "economics",
                                "slippage",
                                "initial_balance",
                                "implementation_sha256",
                            )
                        },
                        sort_keys=True,
                    )
                )
                if len(scopes) != 1 or row.evaluation_split not in {"TRAIN", "VALIDATION", "TEST"}:
                    raise ValueError(
                        "Use identical dataset/config/costs and disjoint named split runs"
                    )
                dataset = session.scalar(
                    select(HistoricalDataset).where(
                        HistoricalDataset.identity_sha256 == row.dataset_sha256
                    )
                )
                if dataset is None:
                    raise ValueError("Historical source dataset unavailable")
                manifest = Manifest.model_validate(dataset.manifest)
                reader = PostgresHistoricalReader(session, ROOT / ".local/market-data")

                def context_at(signal: ResearchSignal, config: BaselineConfig) -> ResearchContext:
                    observations = []
                    cursor = 0
                    while True:
                        batch = reader.read(
                            dataset.id,
                            decision_at=signal.decision_at,
                            after_sequence=cursor,
                            limit=1000,
                        )
                        if not batch:
                            break
                        observations.extend(batch)
                        if len(observations) > 10000:
                            raise ValueError("Feature reconstruction exceeds source bounds")
                        cursor = batch[-1].sequence
                    trailing = observations[-config.warmup_bars :]
                    if any(not isinstance(item.observation, Candle) for item in trailing):
                        raise ValueError("Paired candle source required")
                    return ResearchContext(
                        manifest=manifest,
                        dataset_identity_sha256=dataset.identity_sha256,
                        decision_at=signal.decision_at,
                        candles=tuple(
                            item.observation
                            for item in trailing
                            if isinstance(item.observation, Candle)
                        ),
                        sequences=tuple(item.sequence for item in trailing),
                    )

                extracted = export_samples(path, expected_sha256=identity, context_at=context_at)
                all_samples.extend(extracted)
                if len(all_samples) > 10000:
                    raise ValueError("Export exceeds 10000 candidate samples")
                split_members.extend(
                    (sample.sample_id, row.evaluation_split) for sample in extracted
                )
                hashes.append(identity)
        all_samples.sort(key=lambda sample: sample.decision_at)
        if len({sample.sample_id for sample in all_samples}) != len(all_samples):
            raise ValueError("Duplicate candidate outcomes across source runs")
        scope = json.loads(next(iter(scopes)))
        archive = ReviewedArchive.model_validate(
            {
                **boundaries,
                "dataset_identity": scope["dataset_identity"],
                "target_description": "Positive simulated closed net outcome after recorded risk sizing, executable-side spread, slippage and fees; executed rule-only candidates only. Not broker profitability or a portfolio prediction.",
                "provenance": "UNREVIEWED conditional experiment outcomes; source identities are recorded separately.",
                "source_artifact_sha256": hashes,
                "label_review_attested": False,
                "samples": all_samples,
            }
        )
        for sample in all_samples:
            split = dict(split_members)[sample.sample_id].lower()
            if (
                not getattr(archive, f"{split}_start")
                <= sample.decision_at
                < getattr(archive, f"{split}_end")
            ):
                raise ValueError("Source experiment split disagrees with export boundaries")
        encoded = archive.model_dump_json().encode()
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=args.output.parent, delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, args.output)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        print(
            json.dumps(
                {
                    "archive": str(args.output),
                    "sha256": hashlib.sha256(encoded).hexdigest(),
                    "samples": len(all_samples),
                    "review_required": True,
                    "execution_eligible": False,
                }
            )
        )
        return 0
    except Exception as exc:
        print(
            f"Sample export unavailable ({type(exc).__name__}); no reviewed training data claimed.",
            file=sys.stderr,
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
