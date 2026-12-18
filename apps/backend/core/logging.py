"""JSON log lines for stdout / stderr.

A log collector (CloudWatch, Fluent Bit) can parse one JSON object per line
without any custom pattern.
"""

import json
import logging
from datetime import UTC, datetime

# Attributes every LogRecord has; anything else came from `extra=` and is added to the line
_STANDARD_ATTRS = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName"}


class JsonFormatter(logging.Formatter):
    def format(self, record):
        line = {
            "time": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in vars(record).items():
            if key not in _STANDARD_ATTRS and not key.startswith("_"):
                line[key] = value
        if record.exc_info:
            line["stack"] = self.formatException(record.exc_info)
        # default=str: never fail on a value json cannot encode (UUID, datetime, ...)
        return json.dumps(line, default=str)


class BelowErrorFilter(logging.Filter):
    """Lets only records below ERROR through (errors go to stderr instead)."""

    def filter(self, record):
        return record.levelno < logging.ERROR
