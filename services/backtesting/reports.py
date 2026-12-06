"""Immutable local research artifacts; never production approval records."""

import hashlib
import json
import os
import tempfile
from dataclasses import asdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from services.backtesting.simulation import SimulationReport


def _encode(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    raise TypeError("Unsupported research artifact type")


def save_report(directory: Path, report: SimulationReport, *, inputs: dict[str, Any]) -> Path:
    """Inputs must include source identities, policy, costs, window and provenance.

    The digest protects the saved bytes; it does not attest to external evidence.
    No overwrite is permitted; repeated identical saves verify existing contents.
    """
    required = {"dataset_identity", "config", "window", "economics", "initial_balance", "slippage"}
    if not required <= inputs.keys():
        raise ValueError("Missing reproducibility inputs")
    source_paths = sorted(Path(__file__).parent.glob("*.py")) + [
        Path("services/trading_engine/baseline.py"),
        Path("services/trading_engine/schemas.py"),
        Path("services/market_data/validation.py"),
        Path("services/market_data/schemas.py"),
        Path("services/risk_engine/schemas.py"),
        Path("services/machine_learning/inference.py"),
        Path("services/machine_learning/model.py"),
        Path("services/machine_learning/research.py"),
        Path("services/risk_engine/evaluation.py"),
    ]
    root = Path(__file__).resolve().parents[2]
    sources = {
        str(path.relative_to(root) if path.is_absolute() else path): hashlib.sha256(
            (path if path.is_absolute() else root / path).read_bytes()
        ).hexdigest()
        for path in source_paths
    }
    payload = json.dumps(
        {
            "format_version": 1,
            "inputs": inputs,
            "implementation": sources,
            "report": asdict(report),
        },
        default=_encode,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()
    identity = hashlib.sha256(payload).hexdigest()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{identity}.json"
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=directory, prefix=".report-", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != payload:
                raise ValueError("Research artifact integrity failure") from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return path
