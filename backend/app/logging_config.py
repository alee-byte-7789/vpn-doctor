"""Structured (JSON lines) logging to stdout and logs/vpndoctor.log."""
from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler

from .config import settings

_RESERVED = set(vars(logging.makeLogRecord({})).keys()) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        # Anything passed via `extra={...}` becomes a structured field.
        for key, value in record.__dict__.items():
            if key not in _RESERVED:
                payload[key] = value
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def setup_logging() -> None:
    root = logging.getLogger()
    if getattr(root, "_vpndoctor_configured", False):
        return
    root.setLevel(settings.log_level.upper())
    formatter = JsonFormatter()

    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(formatter)
    root.addHandler(stream)

    try:
        settings.log_dir.mkdir(parents=True, exist_ok=True)
        fh = RotatingFileHandler(
            settings.log_dir / "vpndoctor.log", maxBytes=2_000_000, backupCount=3
        )
        fh.setFormatter(formatter)
        root.addHandler(fh)
    except OSError as exc:  # read-only FS etc. — keep running with stdout only
        root.warning("File logging disabled", extra={"error": str(exc)})

    root._vpndoctor_configured = True  # type: ignore[attr-defined]
