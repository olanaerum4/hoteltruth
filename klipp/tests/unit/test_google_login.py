"""Innlogging med Google: flyten mot et simulert Google."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from api.main import create_app
from core import google_auth
from core.config import Settings
from tests.conftest import RecordingDispatcher


@pytest.fixture
def g_settings(migrated_settings: Settings) -> Settings:
    return migrated_settings.model_copy(
        update={
            "accounts_enabled": True,
            "google_client_id": "cid.apps.googleusercontent.com",
            "google_client_secret": SecretStr("gsecret"),
            "public_base_url": "https://snipt.example",
        }
    )


@pytest.fixture
def gc(g_settings) -> TestClient:
    app = create_app(g_settings, dispatcher=RecordingDispatcher())
    return TestClient(app, base_url="https://testserver", follow_redirects=False)


def start(c: TestClient, next_url: str = "/#lag") -> dict[str, list[str]]:
    r = c.get("/api/auth/google", params={"next": next_url})
    assert r.status_code == 303
    loc = urlparse(r.headers["location"])
    assert loc.netloc == "accounts.google.com"
    return parse_qs(loc.query)


def fake_google(monkeypatch, email="ola@gmail.com", verified=True, seen=None):
    def fetch(settings, code, verifier, *, client=None):
        if seen is not None:
            seen.update(code=code, verifier=verifier)
        if not verified:
            raise google_auth.GoogleAuthError("ikke bekreftet")
        return google_auth.GoogleUser(sub="123", email=email)

    monkeypatch.setattr(google_auth, "fetch_user", fetch)


def test_config_flag(gc, client):
    assert gc.get("/api/config").json()["google_login"] is True
    assert client.get("/api/config").json()["google_login"] is False


def test_disabled_without_keys(client):
    assert client.get("/api/auth/google", follow_redirects=False).status_code == 404


def test_full_login_creates_account(gc, monkeypatch):
    seen: dict = {}
    fake_google(monkeypatch, email="Ola@Gmail.com", seen=seen)
    q = start(gc)
    assert q["redirect_uri"] == ["https://snipt.example/api/auth/google/callback"]
    assert q["code_challenge_method"] == ["S256"] and q["scope"] == ["openid email"]
    r = gc.get("/api/auth/google/callback", params={"code": "abc", "state": q["state"][0]})
    assert r.status_code == 303 and r.headers["location"] == "/#lag"
    assert google_auth.challenge(seen["verifier"]) == q["code_challenge"][0]
    me = gc.get("/api/me").json()
    assert me["email"] == "ola@gmail.com" and me["has_password"] is False
    # passordinnlogging virker ikke for en ren Google-konto
    r = gc.post("/api/auth/login", json={"email": "ola@gmail.com", "password": "!google"})
    assert r.status_code == 401


def test_existing_account_is_reused(gc, monkeypatch):
    r = gc.post("/api/auth/register", json={"email": "kari@gmail.com", "password": "hemmelig123"})
    assert r.status_code == 201
    gc.post("/api/auth/logout")
    fake_google(monkeypatch, email="kari@gmail.com")
    q = start(gc)
    gc.get("/api/auth/google/callback", params={"code": "abc", "state": q["state"][0]})
    me = gc.get("/api/me").json()
    assert me["email"] == "kari@gmail.com" and me["has_password"] is True


def test_wrong_state_is_rejected(gc, monkeypatch):
    fake_google(monkeypatch)
    start(gc)
    r = gc.get("/api/auth/google/callback", params={"code": "abc", "state": "feil"})
    assert r.headers["location"] == "/login.html?error=google"
    assert gc.get("/api/me").status_code == 401


def test_missing_cookie_is_rejected(gc, monkeypatch):
    fake_google(monkeypatch)
    r = gc.get("/api/auth/google/callback", params={"code": "abc", "state": "x"})
    assert r.headers["location"] == "/login.html?error=google"


def test_unverified_email_is_rejected(gc, monkeypatch):
    fake_google(monkeypatch, verified=False)
    q = start(gc)
    r = gc.get("/api/auth/google/callback", params={"code": "abc", "state": q["state"][0]})
    assert r.headers["location"] == "/login.html?error=google"


def test_cancel_returns_to_login(gc):
    start(gc)
    r = gc.get("/api/auth/google/callback", params={"error": "access_denied"})
    assert r.headers["location"] == "/login.html"


@pytest.mark.parametrize("bad", ["https://evil.example", "//evil.example", "/\\evil.example"])
def test_next_must_be_local(gc, monkeypatch, bad):
    fake_google(monkeypatch)
    q = start(gc, bad)
    r = gc.get("/api/auth/google/callback", params={"code": "abc", "state": q["state"][0]})
    assert r.headers["location"] == "/account.html"


def test_delete_google_account_with_email(gc, monkeypatch):
    fake_google(monkeypatch)
    q = start(gc)
    gc.get("/api/auth/google/callback", params={"code": "abc", "state": q["state"][0]})
    assert gc.post("/api/me/delete", json={"password": "feil@x.no"}).status_code == 401
    assert gc.post("/api/me/delete", json={"password": "ola@gmail.com"}).status_code == 204
    assert gc.get("/api/me").status_code == 401


def test_fetch_user_against_fake_google(g_settings):
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth2.googleapis.com":
            seen["form"] = parse_qs(request.content.decode())
            return httpx.Response(200, json={"access_token": "tok"})
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(
            200, json={"sub": "1", "email": "a@gmail.com", "email_verified": True}
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    user = google_auth.fetch_user(g_settings, "code1", "ver1", client=client)
    assert user.email == "a@gmail.com"
    assert seen["auth"] == "Bearer tok"
    assert seen["form"]["code_verifier"] == ["ver1"]
    assert seen["form"]["client_secret"] == ["gsecret"]


@pytest.mark.parametrize(
    ("status", "info"),
    [(400, {}), (200, {"sub": "1", "email": "a@gmail.com", "email_verified": False})],
)
def test_fetch_user_errors(g_settings, status, info):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(status, json={"access_token": "tok"})
        return httpx.Response(200, json=info)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(google_auth.GoogleAuthError):
        google_auth.fetch_user(g_settings, "c", "v", client=client)
