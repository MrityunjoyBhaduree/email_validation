"""JSON logging: every line is one JSON object, with `extra={...}` fields
from the call site kept as their own keys instead of being baked into the
message string, plus a request/task correlation id on every record.

`bind_request_id` / `reset_request_id` are used by RequestIDMiddleware (one
id per HTTP request) and by the Celery task_prerun/task_postrun signals in
config/celery.py (one id per task) — same contextvar, same log shape either
way.
"""

import contextvars
import json
import logging

_request_id_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "request_id", default=None
)

# Attributes a bare LogRecord already carries, plus the two fields the
# stdlib Formatter adds during formatting (message, asctime). Excluded from
# the "extra" merge below so we don't shadow/duplicate the fixed fields.
_RESERVED_RECORD_ATTRS = frozenset(logging.makeLogRecord({}).__dict__) | {"message", "asctime"}


def bind_request_id(request_id: str) -> contextvars.Token:
    return _request_id_ctx.set(request_id)


def reset_request_id(token: contextvars.Token) -> None:
    _request_id_ctx.reset(token)


def get_request_id() -> str | None:
    return _request_id_ctx.get()


class RequestIDLogFilter(logging.Filter):
    """Stamps the current request/task correlation id onto every record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _request_id_ctx.get() or "-"
        return True


class JSONFormatter(logging.Formatter):
    """Renders each LogRecord as one JSON object."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "time": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
        }

        for key, value in record.__dict__.items():
            if key in _RESERVED_RECORD_ATTRS or key in payload:
                continue
            payload[key] = value

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        if record.stack_info:
            payload["stack"] = self.formatStack(record.stack_info)

        return json.dumps(payload, default=str)
