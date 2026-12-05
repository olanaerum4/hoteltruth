"""FastAPI-applikasjonen."""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from core import metrics as _metrics  # noqa: F401  (registrerer metrikkene)
from core.config import Settings, get_settings
from core.errors import KlippError
from core.logging import configure_logging

log = logging.getLogger("klipp.api")
WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(
        title="Klipp", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json"
    )
    app.state.settings = settings

    @app.exception_handler(KlippError)
    async def _klipp_error(_: Request, exc: KlippError) -> JSONResponse:
        log.warning("request failed", extra={"code": exc.code, "detail": exc.detail})
        status = 400 if exc.code == "invalid_input" else 500
        return JSONResponse(
            status_code=status, content={"error": {"code": exc.code, "message": exc.user_message}}
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        msgs = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'][1:])}: {e['msg']}" for e in exc.errors()
        )
        return JSONResponse(
            status_code=422,
            content={
                "error": {"code": "invalid_request", "message": msgs or "Ugyldig forespørsel."}
            },
        )

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error")
        return JSONResponse(
            status_code=500,
            content={
                "error": {"code": "internal_error", "message": "Intern feil. Prøv igjen senere."}
            },
        )

    @app.get("/healthz", tags=["drift"])
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/metrics", tags=["drift"], include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    if WEB_DIR.is_dir():
        app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app
