"""Inspect screenshot and support notes. Never copies displayed costs as history."""

import json
from pathlib import Path
from typing import Any

SOURCES = (
    ("current-reference/reference.json", "CURRENT_SCREENSHOT_REFERENCE_ONLY"),
    ("support/pending.json", "BROKER_REPLY_PENDING"),
    ("support/october-2026-reply.json", "SUPPORT_EMAIL_TRANSCRIPTION"),
)


def _locked(**extra: object) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "import": "NOT_ATTEMPTED",
        "research_import_eligible": False,
        "backtest_eligible": False,
        "execution_eligible": False,
        "live_unlocked": False,
        "empirical_acceptance": False,
        "dispatch": "NOT_ATTEMPTED",
        "historical_applicability": "UNVERIFIED",
        "note": (
            "Current screenshots and support transcriptions are not historical contracts, "
            "costs, or session proof."
        ),
    }
    payload.update(extra)
    return payload


def _unusable(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "status": "NOTE_UNUSABLE",
        "image_count": 0,
        "account_category_verified": False,
        "historical_applicability": "UNVERIFIED",
        "specs_confirmed": False,
        "backtest_eligible": False,
        "execution_eligible": False,
    }


def _image_count(payload: dict[str, Any]) -> int:
    images = payload.get("images")
    if isinstance(images, list):
        return len(images)
    hashes = payload.get("image_sha256")
    if isinstance(hashes, list):
        return len(hashes)
    return 0


def public_notes(folder: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    for relative, expected in SOURCES:
        path = folder / relative
        if not path.is_file():
            continue
        raw = path.read_bytes()
        if len(raw) > 64 * 1024:
            files.append(_unusable(relative))
            continue
        try:
            payload = json.loads(raw.decode())
        except (ValueError, UnicodeDecodeError):
            files.append(_unusable(relative))
            continue
        if (
            not isinstance(payload, dict)
            or payload.get("backtest_eligible") is True
            or payload.get("execution_eligible") is True
            or payload.get("empirical_acceptance") is True
            or payload.get("actual_user_account_category_independently_verified") is True
            or payload.get("historical_specs_confirmed") is True
            or payload.get("download_source_equivalence_verified") is True
            or payload.get("historical_applicability") not in (None, "UNVERIFIED")
        ):
            files.append(_unusable(relative))
            continue
        state = payload.get("state")
        if relative.endswith("reference.json") and state != expected:
            files.append(_unusable(relative))
            continue
        if relative.endswith("pending.json") and state != expected:
            files.append(_unusable(relative))
            continue
        files.append(
            {
                "name": relative,
                "status": expected if state is None else state,
                "image_count": _image_count(payload),
                "account_category_verified": False,
                "historical_applicability": "UNVERIFIED",
                "specs_confirmed": False,
                "backtest_eligible": False,
                "execution_eligible": False,
            }
        )
    if not files:
        status = "NO_STORED_NOTE"
    elif any(item["status"] == "NOTE_UNUSABLE" for item in files):
        status = "NOTE_UNUSABLE"
    else:
        status = "CURRENT_NOTES_NOT_HISTORICAL"
    return _locked(status=status, file_count=len(files), files=files)
