import json
import logging
from datetime import UTC, datetime


class SafeJsonFormatter(logging.Formatter):
    """Only allow named event codes; never serialize arbitrary messages or exceptions."""

    def format(self, record: logging.LogRecord) -> str:
        code = record.getMessage()
        if code not in {"api_started", "api_stopped", "database_unavailable"}:
            code = "application_event"
        return json.dumps(
            {"time": datetime.now(UTC).isoformat(), "level": record.levelname, "event": code}
        )


def configure_logging() -> logging.Logger:
    logger = logging.getLogger("legibel")
    handler = logging.StreamHandler()
    handler.setFormatter(SafeJsonFormatter())
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger
