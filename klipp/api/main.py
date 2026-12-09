"""FastAPI-applikasjonen."""

from __future__ import annotations

import logging
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.auth import CsrfMiddleware
from api.auth import router as auth_router
from api.dispatch import CeleryDispatcher, Dispatcher
from api.editor import router as editor_router
from api.limits import BodyTooLarge, MaxBodySizeMiddleware
from api.ratelimit import SlidingWindowRateLimiter
from api.routes import router
from api.security import SecurityHeadersMiddleware
from core import metrics as _metrics  # noqa: F401  (registrerer metrikkene)
from core.config import Settings, get_settings
from core.errors import KlippError
from core.logging import configure_logging

log = logging.getLogger("klipp.api")
WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def _origin(url: str) -> str:
    parts = urlparse(url)
    return f"{parts.scheme}://{parts.netloc}"


def create_app(settings: Settings | None = None, dispatcher: Dispatcher | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(
        title="Snipt", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json"
    )
    app.state.settings = settings
    app.state.dispatcher = dispatcher or CeleryDispatcher()
    app.state.rate_limiter = SlidingWindowRateLimiter(
        settings.rate_limit_jobs_per_window, settings.rate_limit_window_seconds
    )
    app.add_middleware(MaxBodySizeMiddleware, max_bytes=settings.max_request_bytes)
    app.add_middleware(
        SecurityHeadersMiddleware,
        hsts=settings.public_base_url.startswith("https://"),
        frame_ancestors=settings.frame_ancestors,
        analytics_origin=_origin(settings.analytics["src"]) if settings.analytics else "",
    )
    app.add_middleware(CsrfMiddleware, trusted_hosts=settings.trusted_origin_hosts)
    app.include_router(router)
    app.include_router(auth_router)
    app.include_router(editor_router)

    @app.exception_handler(BodyTooLarge)
    async def _too_large(_: Request, __: BodyTooLarge) -> JSONResponse:
        mb = settings.max_request_bytes // (1024 * 1024)
        return JSONResponse(
            status_code=413,
            content={
                "error": {
                    "code": "payload_too_large",
                    "message": f"The file is too large (maximum {mb} MB).",
                }
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404 and not isinstance(exc.detail, str):
            exc.detail = "Not found."
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": f"http_{exc.status_code}", "message": str(exc.detail)}},
            headers=exc.headers,
        )

    @app.exception_handler(KlippError)
    async def _klipp_error(_: Request, exc: KlippError) -> JSONResponse:
        log.warning("request failed", extra={"code": exc.code, "detail": exc.detail})
        status = {"invalid_input": 400, "billing_error": 503}.get(exc.code, 500)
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
            content={"error": {"code": "invalid_request", "message": msgs or "Invalid request."}},
        )

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error")
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": "Internal error. Please try again later.",
                }
            },
        )

    # Søkemotorer: hvilke sider som skal indekseres, med adresse fra PUBLIC_BASE_URL.
    public_pages = ("/", "/support.html")

    @app.get("/robots.txt", include_in_schema=False)
    def robots() -> Response:
        base = settings.public_base_url.rstrip("/")
        lines = [
            "User-agent: *",
            "Disallow: /api/",
            "Disallow: /job.html",
            "Disallow: /editor.html",
            "Disallow: /account.html",
            "Disallow: /checkout.html",
            "Allow: /",
            f"Sitemap: {base}/sitemap.xml",
        ]
        return Response("\n".join(lines) + "\n", media_type="text/plain")

    @app.get("/sitemap.xml", include_in_schema=False)
    def sitemap() -> Response:
        base = settings.public_base_url.rstrip("/")
        urls = "".join(f"<url><loc>{base}{path}</loc></url>" for path in public_pages)
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
        )
        return Response(xml, media_type="application/xml")

    @app.get("/healthz", tags=["drift"])
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/metrics", tags=["drift"], include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    if WEB_DIR.is_dir():
        app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app
