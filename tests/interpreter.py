"""Use the active interpreter so CI does not require a local .venv path."""

import sys

PYTHON = sys.executable
ALEMBIC = [PYTHON, "-m", "alembic"]
