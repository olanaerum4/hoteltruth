"""Strukturert JSON-logging med job_id og steg i hver linje."""

from __future__ import annotations

import contextlib
import contextvars
import json
import logging
import sys
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

job_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("job_id", default=None)
step_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("step", default=None)

_RESERVED = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "job_id", "step"}
_base_factory = logging.getLogRecordFactory()


def _record_factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
    """Fanger job_id og steg når loggposten opprettes (ikke når den formateres)."""
    record = _base_factory(*args, **kwargs)
    record.job_id = job_id_var.get()
    record.step = step_var.get()
    return record


logging.setLogRecordFactory(_record_factory)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "job_id": getattr(record, "job_id", job_id_var.get()),
            "step": getattr(record, "step", step_var.get()),
        }
        for key, value in record.__dict__.items():
            if key not in _RESERVED and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    for noisy in ("httpx", "httpx2", "httpcore", "urllib3", "faster_whisper"):
        logging.getLogger(noisy).setLevel(max(logging.WARNING, root.level))


@contextlib.contextmanager
def job_context(job_id: str | None) -> Iterator[None]:
    token = job_id_var.set(job_id)
    try:
        yield
    finally:
        job_id_var.reset(token)


@contextlib.contextmanager
def step_context(step: str, logger: logging.Logger | None = None) -> Iterator[None]:
    """Setter steg i loggkonteksten og logger varigheten når steget er ferdig."""
    from core import metrics

    log = logger or logging.getLogger("klipp.step")
    token = step_var.set(step)
    start = time.perf_counter()
    log.info("step started")
    status = "ok"
    try:
        yield
    except BaseException:
        status = "error"
        raise
    finally:
        duration = time.perf_counter() - start
        metrics.STEP_DURATION.labels(step=step, status=status).observe(duration)
        log.info("step finished", extra={"duration_s": round(duration, 3), "status": status})
        step_var.reset(token)
