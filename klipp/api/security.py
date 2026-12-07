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
# Betalingssiden laster Stripe.js og Stripes skjema-rammer (Stripes egen CSP-oppskrift).
# Bare /checkout.html får dette; resten av nettstedet beholder den strenge policyen.
CHECKOUT_PATH = "/checkout.html"
CHECKOUT_CSP = (
    CSP.replace(
        "script-src 'self'", "script-src 'self' https://js.stripe.com https://*.js.stripe.com"
    )
    .replace(
        "connect-src 'self'",
        "connect-src 'self' https://api.stripe.com https://*.stripe.com",
    )
    .replace("img-src 'self' data: blob:", "img-src 'self' data: blob: https://*.stripe.com")
    + "; frame-src https://js.stripe.com https://*.js.stripe.com https://hooks.stripe.com"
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


def _allow_origin(csp: str, origin: str) -> str:
    """Legger en ekstra opprinnelse til script-src og connect-src."""
    parts = []
    for directive in csp.split("; "):
        if directive.startswith(("script-src ", "connect-src ")):
            directive = f"{directive} {origin}"
        parts.append(directive)
    return "; ".join(parts)


class SecurityHeadersMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        hsts: bool = False,
        frame_ancestors: str = "",
        analytics_origin: str = "",
    ) -> None:
        self.app = app
        self.hsts = hsts
        # Nettsteder som får vise siden i en ramme (f.eks. https://huggingface.co).
        # Tomt betyr ingen, som er det tryggeste.
        self.frame_ancestors = " ".join(frame_ancestors.replace(",", " ").split())
        self.page_csp = CSP
        self.checkout_csp = CHECKOUT_CSP
        if self.frame_ancestors:
            ancestors = f"frame-ancestors 'self' {self.frame_ancestors}"
            self.page_csp = CSP.replace("frame-ancestors 'none'", ancestors)
            self.checkout_csp = CHECKOUT_CSP.replace("frame-ancestors 'none'", ancestors)
        # Analyseskriptet (Plausible/Umami) får lastes og sende hendelser, og ingenting annet.
        if analytics_origin:
            self.page_csp = _allow_origin(self.page_csp, analytics_origin)
            self.checkout_csp = _allow_origin(self.checkout_csp, analytics_origin)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        if path.startswith("/api/docs"):
            csp = DOCS_CSP
        elif path == CHECKOUT_PATH:
            csp = self.checkout_csp
        else:
            csp = self.page_csp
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
