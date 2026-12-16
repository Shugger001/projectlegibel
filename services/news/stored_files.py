"""Inspect local calendar files. Never fetches a feed or copies event titles."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from services.news.schemas import CalendarSnapshot

LIMIT = 10 * 1024 * 1024


def _locked(**extra: object) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "execution_eligible": False,
        "live_unlocked": False,
        "dispatch": "NOT_ATTEMPTED",
        "fetch": "NOT_ATTEMPTED",
        "import": "NOT_ATTEMPTED",
        "empirical_acceptance": False,
        "note": "A stored file is not an authorized live calendar feed or trading clearance.",
    }
    payload.update(extra)
    return payload


def _classify(payload: object) -> dict[str, Any]:
    if isinstance(payload, list):
        rows = [item for item in payload if isinstance(item, dict)]
        ff_shaped = bool(
            rows
            and all("title" in item and ("country" in item or "date" in item) for item in rows)
        )
        return {
            "layout": "UNAUTHORIZED_LAYOUT" if ff_shaped else "LIST_UNUSABLE",
            "row_count": len(rows),
            "attested": False,
        }
    if isinstance(payload, dict):
        try:
            snapshot = CalendarSnapshot.model_validate(payload)
        except Exception:
            return {"layout": "NOT_A_SNAPSHOT", "row_count": 0, "attested": False}
        attested = bool(
            snapshot.rights_confirmed
            and snapshot.source_verified_attested
            and snapshot.coverage_complete_attested
        )
        return {
            "layout": "SNAPSHOT_ATTESTED" if attested else "SNAPSHOT_UNATTESTED",
            "row_count": len(snapshot.events),
            "attested": attested,
        }
    return {"layout": "UNREADABLE", "row_count": 0, "attested": False}


def inspect_folders(*folders: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    for folder in folders:
        if not folder.is_dir():
            continue
        for path in sorted(folder.iterdir()):
            if not path.is_file() or path.suffix != ".json":
                continue
            raw = path.read_bytes()
            if len(raw) > LIMIT:
                files.append(
                    {
                        "name": path.name,
                        "layout": "TOO_LARGE",
                        "row_count": 0,
                        "attested": False,
                    }
                )
                continue
            try:
                payload = json.loads(raw.decode())
            except (ValueError, UnicodeDecodeError):
                files.append(
                    {
                        "name": path.name,
                        "layout": "UNREADABLE",
                        "row_count": 0,
                        "attested": False,
                    }
                )
                continue
            classified = _classify(payload)
            files.append({"name": path.name, **classified})
    layouts = {item["layout"] for item in files}
    if not files:
        status = "NO_STORED_FILE"
    elif "UNAUTHORIZED_LAYOUT" in layouts or "LIST_UNUSABLE" in layouts:
        status = "UNAUTHORIZED_LAYOUT"
    elif "SNAPSHOT_UNATTESTED" in layouts or "NOT_A_SNAPSHOT" in layouts:
        status = "SNAPSHOT_UNATTESTED"
    elif layouts == {"SNAPSHOT_ATTESTED"}:
        status = "SNAPSHOT_ATTESTED"
    else:
        status = "STORED_FILES_UNUSABLE"
    return _locked(
        status=status,
        file_count=len(files),
        files=files,
    )
