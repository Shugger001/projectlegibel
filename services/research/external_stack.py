"""Wire OpenBB, GS Quant, local agent skills and paper Alpaca observation.

None of these adapters submit orders, arm demo dispatch, or unlock live trading.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import os
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
SKILLS_DIR = ROOT / "configs" / "agent_skills"
PAPER_ACCOUNT_URL = "https://paper-api.alpaca.markets/v2/account"


def _locked(**extra: object) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "execution_eligible": False,
        "live_unlocked": False,
        "dispatch": "NOT_ATTEMPTED",
        "empirical_acceptance": False,
    }
    payload.update(extra)
    return payload


def _library(name: str, module: str) -> dict[str, Any]:
    spec = importlib.util.find_spec(module)
    if spec is None:
        return _locked(
            name=name,
            status="LIBRARY_NOT_INSTALLED",
            module=module,
            note="Install is optional. Presence is not licensed evidence or a live feed.",
        )
    return _locked(
        name=name,
        status="LIBRARY_PRESENT",
        module=module,
        note="The library is importable. It is not a broker channel or empirical acceptance.",
    )


def probe_openbb() -> dict[str, Any]:
    report = _library("openbb", "openbb")
    if report["status"] != "LIBRARY_PRESENT":
        return report
    try:
        obb = importlib.import_module("openbb").obb
        namespaces = tuple(
            name
            for name in ("equity", "crypto", "economy", "news", "currency")
            if hasattr(obb, name)
        )
        report["namespaces"] = list(namespaces)
    except Exception:
        report["status"] = "LIBRARY_IMPORT_FAILED"
        report["namespaces"] = []
    return report


def probe_gs_quant() -> dict[str, Any]:
    report = _library("gs-quant", "gs_quant")
    if report["status"] != "LIBRARY_PRESENT":
        return report
    try:
        timeseries = importlib.import_module("gs_quant.timeseries")
        report["timeseries"] = hasattr(timeseries, "volatility")
    except Exception:
        report["status"] = "LIBRARY_IMPORT_FAILED"
        report["timeseries"] = False
    return report


def probe_agent_skills(folder: Path | None = None) -> dict[str, Any]:
    path = folder or SKILLS_DIR
    files = sorted(path.glob("*/SKILL.md")) if path.is_dir() else []
    vendor = ROOT / ".local/research/agent_skills"
    return _locked(
        name="agent_skills",
        status="SKILLS_PRESENT" if files else "SKILLS_MISSING",
        local_skill_count=len(files),
        local_skills=[str(item.parent.name) for item in files],
        vendor_clone=vendor.is_dir(),
        note="Local skills are Legibel research prompts. A Jane Street clone is optional and unread unless you place it under .local/research/agent_skills.",
    )


def _paper_trade_requested() -> bool:
    raw = os.environ.get("ALPACA_PAPER_TRADE", "true").strip().lower()
    return raw in {"", "true", "1", "yes"}


def probe_alpaca(
    *,
    fetch: bool = True,
    api_key: str | None = None,
    secret_key: str | None = None,
    paper: bool | None = None,
) -> dict[str, Any]:
    key = (api_key if api_key is not None else os.environ.get("ALPACA_API_KEY", "")).strip()
    secret = (
        secret_key if secret_key is not None else os.environ.get("ALPACA_SECRET_KEY", "")
    ).strip()
    paper_ok = _paper_trade_requested() if paper is None else paper
    if not paper_ok:
        return _locked(
            name="alpaca",
            status="LIVE_REFUSED",
            paper=False,
            orders="REFUSED",
            note="Alpaca live mode is refused. Paper observation is the only permitted wiring.",
        )
    if not key or not secret:
        return _locked(
            name="alpaca",
            status="CREDENTIALS_MISSING",
            paper=True,
            orders="REFUSED",
            note="Paper keys are optional. Missing keys do not invent an account.",
        )
    if not fetch:
        return _locked(
            name="alpaca",
            status="PAPER_KEYS_PRESENT",
            paper=True,
            orders="REFUSED",
        )
    request = Request(
        PAPER_ACCOUNT_URL,
        headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret},
        method="GET",
    )
    try:
        with urlopen(request, timeout=3) as response:  # noqa: S310
            body = json.loads(response.read().decode())
    except HTTPError as exc:
        return _locked(
            name="alpaca",
            status="PAPER_HTTP_ERROR",
            paper=True,
            orders="REFUSED",
            http_status=exc.code,
        )
    except (URLError, TimeoutError, ValueError, json.JSONDecodeError):
        return _locked(
            name="alpaca",
            status="PAPER_UNAVAILABLE",
            paper=True,
            orders="REFUSED",
        )
    if not isinstance(body, dict):
        return _locked(name="alpaca", status="PAPER_UNAVAILABLE", paper=True, orders="REFUSED")
    return _locked(
        name="alpaca",
        status="PAPER_ACCOUNT_OBSERVED",
        paper=True,
        orders="REFUSED",
        account_status=str(body.get("status") or "UNKNOWN"),
        trading_blocked=bool(body.get("trading_blocked", True)),
        note="Paper account observation is not an order, demo arming, or live unlock.",
    )


def refuse_alpaca_order() -> dict[str, Any]:
    return _locked(
        name="alpaca",
        status="CHANNEL_NOT_ARMED",
        paper=True,
        orders="REFUSED",
        note="The Alpaca adapter never submits orders.",
    )


def probe_all(
    *,
    fetch_alpaca: bool = True,
    skills: Path | None = None,
    api_key: str | None = None,
    secret_key: str | None = None,
    paper: bool | None = None,
) -> dict[str, Any]:
    libraries = {
        "openbb": probe_openbb(),
        "gs_quant": probe_gs_quant(),
        "agent_skills": probe_agent_skills(skills),
        "alpaca": probe_alpaca(
            fetch=fetch_alpaca, api_key=api_key, secret_key=secret_key, paper=paper
        ),
    }
    return _locked(
        status="EXTERNAL_STACK",
        libraries=libraries,
        note="Wired research adapters cannot dispatch, arm, or unlock live trading.",
    )
