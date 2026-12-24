import json
import logging
import re
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_BEARER = re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+")
_DSN = re.compile(r"://[^\s/:@]+:[^\s@]+@")
_API_KEY = re.compile(r"\b(?:AIza[A-Za-z0-9_-]{20,}|gsk_[A-Za-z0-9]{20,})")
_JWT = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*")
SENSITIVE_KEYS = frozenset({"password", "token", "authorization", "jwt_secret", "api_key", "email"})
EXTRA_FIELDS = (
    "user_id",
    "tool_name",
    "duration_ms",
    "ok",
    "error_code",
    "method",
    "path",
    "status",
    "latency_ms",
    "provider",
    "model",
    "prompt_tokens",
    "output_tokens",
    "tool_calls",
    "status_code",
    "exception_class",
    "provider_error",
    "retry_after",
    "attempt",
    "failover_triggered",
)


def redact(value: Any) -> Any:
    if isinstance(value, str):
        value = _BEARER.sub("Bearer [redacted]", value)
        value = _JWT.sub("[redacted-jwt]", value)
        value = _DSN.sub("://[redacted]@", value)
        value = _API_KEY.sub("[redacted-key]", value)
        return _EMAIL.sub("[redacted-email]", value)
    if isinstance(value, dict):
        return {
            key: "[redacted]" if str(key).lower() in SENSITIVE_KEYS else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list | tuple):
        return [redact(item) for item in value]
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage()),
            "request_id": request_id_var.get(),
        }
        for field in EXTRA_FIELDS:
            if hasattr(record, field):
                payload[field] = redact(getattr(record, field))
        if record.exc_info:
            payload["exception"] = redact(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    for name in ("httpx", "httpx2"):
        logging.getLogger(name).setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").disabled = True
