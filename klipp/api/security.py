"""Sikkerhetshoder på alle svar.

Frontenden bruker bare egne filer (ingen inline-skript eller CDN), så en streng
Content-Security-Policy er mulig. /api/docs (Swagger) henter fra CDN og får derfor
en egen, mildere policy.
"""

from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send

CSP = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self' data: blob:",
        "media-src 'self' blob:",
        "connect-src 'self'",
        "font-src 'self'",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
DOCS_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "img-src 'self' data: https://fastapi.tiangolo.com; frame-ancestors 'none'"
)


# Sider, skript og stilark sjekkes mot serveren hver gang (ETag gir raske 304-svar),
# så en ny deploy vises med en gang i stedet for etter nettleserens egen gjetning.
REVALIDATE_SUFFIXES = (".html", ".js", ".css")


def _revalidate(path: str) -> bool:
    return not path.startswith("/api/") and (
        path.endswith("/") or path.endswith(REVALIDATE_SUFFIXES)
    )


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp, *, hsts: bool = False, frame_ancestors: str = "") -> None:
        self.app = app
        self.hsts = hsts
        # Nettsteder som får vise siden i en ramme (f.eks. https://huggingface.co).
        # Tomt betyr ingen, som er det tryggeste.
        self.frame_ancestors = " ".join(frame_ancestors.replace(",", " ").split())
        self.page_csp = CSP
        if self.frame_ancestors:
            self.page_csp = CSP.replace(
                "frame-ancestors 'none'", f"frame-ancestors 'self' {self.frame_ancestors}"
            )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        csp = DOCS_CSP if path.startswith("/api/docs") else self.page_csp
        revalidate = _revalidate(path)

        async def wrapped(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {k.lower() for k, _ in headers}
                extra = {
                    b"content-security-policy": csp.encode(),
                    b"x-content-type-options": b"nosniff",
                    b"referrer-policy": b"strict-origin-when-cross-origin",
                    b"permissions-policy": b"camera=(), microphone=(), geolocation=()",
                    b"cross-origin-opener-policy": b"same-origin",
                }
                if not self.frame_ancestors:
                    extra[b"x-frame-options"] = b"DENY"
                if revalidate:
                    extra[b"cache-control"] = b"no-cache"
                if self.hsts:
                    extra[b"strict-transport-security"] = b"max-age=31536000; includeSubDomains"
                headers += [(k, v) for k, v in extra.items() if k not in present]
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, wrapped)
