import json
import logging

import pytest

from core.logging import JsonFormatter, configure_logging, job_context, step_context


def _capture(caplog_records):
    fmt = JsonFormatter()
    return [json.loads(fmt.format(r)) for r in caplog_records]


def test_json_lines_include_job_and_step(caplog):
    caplog.set_level(logging.INFO)
    log = logging.getLogger("t")
    with job_context("job-1"), step_context("render", log):
        log.info("hei", extra={"clip": 2})
    lines = _capture(caplog.records)
    assert all(line["job_id"] == "job-1" for line in lines)
    assert all(line["step"] == "render" for line in lines)
    assert lines[1]["clip"] == 2
    assert lines[-1]["msg"] == "step finished"
    assert lines[-1]["status"] == "ok"
    assert "duration_s" in lines[-1]


def test_step_context_marks_error(caplog):
    caplog.set_level(logging.INFO)
    with pytest.raises(ValueError), step_context("x"):
        raise ValueError("boom")
    last = _capture(caplog.records)[-1]
    assert last["status"] == "error"


def test_exception_formatting():
    try:
        raise RuntimeError("x")
    except RuntimeError:
        import sys

        rec = logging.LogRecord("n", logging.ERROR, "", 1, "feil", None, sys.exc_info())
    out = json.loads(JsonFormatter().format(rec))
    assert "RuntimeError" in out["exc"]
    assert out["job_id"] is None


def test_configure_logging():
    configure_logging("WARNING")
    assert logging.getLogger().level == logging.WARNING
    configure_logging("INFO")
