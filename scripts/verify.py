"""Run foundation and domain checks, requiring an explicit isolated PostgreSQL test database."""

import os
import subprocess
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".local/test.env")
if not os.environ.get("TEST_DATABASE_URL"):
    raise SystemExit(
        "Run .venv/bin/python scripts/database.py first; database tests must not skip."
    )
for command in [
    [".venv/bin/python", "-m", "pytest", "tests", "-q"],
    [
        ".venv/bin/ruff",
        "check",
        "apps",
        "packages",
        "services",
        "windows",
        "database",
        "scripts",
        "tests",
    ],
    [
        ".venv/bin/ruff",
        "format",
        "--check",
        "apps",
        "packages",
        "services",
        "windows",
        "database",
        "scripts",
        "tests",
    ],
    [".venv/bin/mypy", "apps/api", "packages", "services", "windows"],
    [".venv/bin/pip", "check"],
    ["npm", "--prefix", "apps/dashboard", "run", "format:check"],
    ["npm", "--prefix", "apps/dashboard", "test"],
    ["npm", "--prefix", "apps/dashboard", "run", "typecheck"],
    ["npm", "--prefix", "apps/dashboard", "run", "build"],
]:
    subprocess.run(command, cwd=ROOT, check=True)
