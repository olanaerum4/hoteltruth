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
    assert "/api/auth/register" in js and "/api/billing/checkout" in js
    # next-parameteren godtar bare lokale stier (ingen åpen omdirigering)
    assert 'startsWith("//")' in js
