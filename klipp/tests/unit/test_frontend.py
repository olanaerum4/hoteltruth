def test_static_pages_served(client):
    r = client.get("/")
    assert r.status_code == 200 and 'id="job-form"' in r.text
    assert 'type="checkbox"' in r.text and "rights_confirmed" in r.text
    job = client.get("/job.html")
    assert job.status_code == 200 and 'id="steps"' in job.text
    js = client.get("/app.js")
    assert js.status_code == 200 and "/api/jobs" in js.text
    assert client.get("/styles.css").status_code == 200


def test_public_config(client, migrated_settings):
    cfg = client.get("/api/config").json()
    assert cfg["max_upload_mb"] == migrated_settings.max_upload_mb
    assert cfg["default_subtitle_style"] == "bold"
    assert "secret" not in str(cfg).lower() and "key" not in str(cfg).lower()


def test_images_have_alt_or_are_decorative(client):
    import re

    for page in ("/", "/job.html"):
        html = client.get(page).text
        for img in re.findall(r"<img[^>]*>", html):
            assert "alt=" in img
        assert 'lang="en"' in html
        assert 'class="skip"' in html


def test_security_headers(client):
    r = client.get("/")
    csp = r.headers["content-security-policy"]
    assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert "unsafe-inline" not in csp
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "strict-transport-security" not in r.headers  # bare med https
    api = client.get("/api/config")
    assert api.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "cdn.jsdelivr.net" in client.get("/api/docs").headers["content-security-policy"]


def test_hsts_when_https(settings):
    from fastapi.testclient import TestClient

    from api.main import create_app

    app = create_app(settings.model_copy(update={"public_base_url": "https://snipt.example"}))
    r = TestClient(app).get("/healthz")
    assert r.headers["strict-transport-security"].startswith("max-age=")


def test_legal_pages_linked(client):
    for page in ("/terms.html", "/privacy.html"):
        r = client.get(page)
        assert r.status_code == 200 and 'lang="en"' in r.text
    for page in ("/", "/job.html"):
        html = client.get(page).text
        assert 'href="/terms.html"' in html and 'href="/privacy.html"' in html


def test_account_pages_served(client):
    for page, marker in (
        ("/login.html", 'id="auth-form"'),
        ("/reset.html", 'id="forgot-form"'),
        ("/account.html", 'id="job-list"'),
    ):
        r = client.get(page)
        assert r.status_code == 200 and marker in r.text and 'lang="en"' in r.text
        assert 'href="/privacy.html"' in r.text
    js = client.get("/app.js").text
    assert "/api/auth/register" in js and "/checkout.html" in js
    assert "/api/billing/checkout" in client.get("/checkout.js").text
    # next-parameteren godtar bare lokale stier (ingen åpen omdirigering)
    assert 'startsWith("//")' in js


def test_frame_ancestors_opt_in():
    # Hugging Face Spaces viser appen i en ramme på huggingface.co.
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from api.security import SecurityHeadersMiddleware

    app = FastAPI()
    app.get("/")(lambda: {"ok": True})
    app.add_middleware(SecurityHeadersMiddleware, frame_ancestors="https://huggingface.co")
    r = TestClient(app).get("/")
    assert "frame-ancestors 'self' https://huggingface.co" in r.headers["content-security-policy"]
    assert "x-frame-options" not in r.headers


def test_space_files_are_consistent():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    readme = (root / "deploy" / "huggingface" / "README.md").read_text()
    assert "sdk: docker" in readme and "app_port: 7860" in readme
    docker = (root / "deploy" / "huggingface" / "Dockerfile").read_text()
    assert "redis-server" in docker and "scripts/space-start.sh" in docker
    start = (root / "scripts" / "space-start.sh").read_text()
    assert "railway-start.sh" in start and "7860" in start


def test_editor_page_served(client):
    import re

    r = client.get("/editor.html")
    assert r.status_code == 200 and 'id="stage"' in r.text and 'lang="en"' in r.text
    assert 'src="/editor.js"' in r.text
    # Streng CSP: ingen inline-stiler eller inline-skript.
    assert not re.search(r"\sstyle=", r.text) and "<script>" not in r.text
    js = client.get("/editor.js")
    assert js.status_code == 200 and "/editor" in js.text
    job = client.get("/job.html").text
    assert "clip-edit" in job
    assert "/editor.html?id=" in client.get("/app.js").text


def test_landing_sections_and_pricing_preview(client, monkeypatch, tmp_path):
    import re

    from api import routes

    page = client.get("/").text
    for anchor in ('id="why"', 'id="for-whom"', 'id="frames"', 'id="why-price"'):
        assert anchor in page
    # Prisene skjules ikke lenger i HTML-en; JS skjuler dem bare uten backend.
    assert not re.search(r'id="pricing"[^>]*hidden', page)

    cfg = client.get("/api/config").json()
    # Uten kontoer og betaling vises alle planene som en forsmak.
    assert [p["name"] for p in cfg["plans"]] == ["free", "pro", "studio"]
    assert len(cfg["examples"]) <= 3
    assert all(u.startswith("/examples/") and u.endswith(".mp4") for u in cfg["examples"])

    examples = tmp_path / "examples"
    examples.mkdir()
    monkeypatch.setattr(routes, "EXAMPLES_DIR", examples)
    assert client.get("/api/config").json()["examples"] == []

    for name in ("c.mp4", "a.mp4", "b.mp4", "d.mp4", "notes.txt"):
        (examples / name).write_bytes(b"x")
    monkeypatch.setattr(routes, "EXAMPLES_DIR", examples)
    assert client.get("/api/config").json()["examples"] == [
        "/examples/a.mp4",
        "/examples/b.mp4",
        "/examples/c.mp4",
    ]


def test_pages_and_scripts_are_revalidated(client):
    for path in ("/", "/login.html", "/app.js", "/styles.css"):
        r = client.get(path)
        assert r.status_code == 200, path
        assert r.headers["cache-control"] == "no-cache", path
    assert "no-cache" not in client.get("/favicon.svg").headers.get("cache-control", "")


def test_checkout_page_csp_allows_only_stripe(client):
    page = client.get("/checkout.html")
    assert page.status_code == 200
    assert "https://js.stripe.com/dahlia/stripe.js" in page.text
    csp = page.headers["content-security-policy"]
    assert "script-src 'self' https://js.stripe.com" in csp
    assert "frame-src https://js.stripe.com" in csp
    # resten av nettstedet slipper ikke inn Stripe
    assert "stripe" not in client.get("/").headers["content-security-policy"]


def test_support_page(client):
    r = client.get("/support.html")
    assert r.status_code == 200 and "hello@sniptclips.com" in r.text
    for page in ("/", "/terms.html", "/privacy.html", "/login.html", "/account.html"):
        assert 'href="/support.html"' in client.get(page).text, page


def test_robots_sitemap_and_share_tags(client, migrated_settings):
    base = migrated_settings.public_base_url.rstrip("/")
    robots = client.get("/robots.txt")
    assert robots.status_code == 200 and f"Sitemap: {base}/sitemap.xml" in robots.text
    assert "Disallow: /api/" in robots.text
    sitemap = client.get("/sitemap.xml")
    assert sitemap.headers["content-type"].startswith("application/xml")
    assert (
        f"<loc>{base}/</loc>" in sitemap.text and f"<loc>{base}/support.html</loc>" in sitemap.text
    )
    page = client.get("/").text
    assert 'property="og:image"' in page and 'name="twitter:card"' in page
    assert client.get("/og.png").headers["content-type"] == "image/png"


def test_analytics_off_by_default(client):
    assert client.get("/api/config").json()["analytics"] is None
    assert "plausible" not in client.get("/").headers["content-security-policy"]


def test_analytics_plausible(migrated_settings, dispatcher):
    from fastapi.testclient import TestClient

    from api.main import create_app

    s = migrated_settings.model_copy(
        update={"analytics_provider": "plausible", "analytics_site": "sniptclips.com"}
    )
    c = TestClient(create_app(s, dispatcher=dispatcher))
    assert c.get("/api/config").json()["analytics"] == {
        "provider": "plausible",
        "site": "sniptclips.com",
        "src": "https://plausible.io/js/script.js",
    }
    for path in ("/", "/checkout.html"):
        csp = c.get(path).headers["content-security-policy"]
        assert "script-src 'self'" in csp and "https://plausible.io" in csp.split("script-src")[1]
        assert "https://plausible.io" in csp.split("connect-src")[1].split(";")[0]
    assert "/analytics.js" in c.get("/app.js").text


def test_checkout_appearance_uses_only_supported_keys(client):
    """initCheckoutFormSdk avviser ukjente appearance-nøkler, og da vises ikke skjemaet."""
    js = client.get("/checkout.js").text
    block = js.split("const APPEARANCE = {", 1)[1].split("\n};", 1)[0]
    assert "rules" not in block
    keys = {line.strip().split(":")[0] for line in block.splitlines() if ":" in line}
    allowed = {
        "theme", "labels", "inputs", "variables", "borderRadius", "colorBackground",
        "colorDanger", "colorPrimary", "colorSuccess", "colorText", "fontFamily",
        "fontSizeBase", "spacingUnit",
    }  # fmt: skip
    assert keys <= allowed, keys - allowed
