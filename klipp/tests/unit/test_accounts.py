"""Kontoer, kvoter og Stripe: kjernefunksjoner og API."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from api.main import create_app
from core import accounts, billing
from core.config import Settings
from core.mail import send_mail
from db import repo
from db.models import Job, JobStatus, User
from db.session import session_scope
from tests.conftest import RecordingDispatcher

PUBLIC = ["93.184.216.34"]
WEBHOOK_SECRET = "whsec_test"


@pytest.fixture(autouse=True)
def _public_dns(monkeypatch):
    monkeypatch.setattr("core.ingest._resolve", lambda host: PUBLIC)


# --- Kjernefunksjoner ---------------------------------------------------------


def test_password_hashing():
    h = accounts.hash_password("correct horse")
    assert h.startswith("scrypt$") and "correct" not in h
    assert accounts.verify_password("correct horse", h)
    assert not accounts.verify_password("wrong horse", h)
    assert not accounts.verify_password("x", "garbage")
    assert not accounts.verify_password("x", "bcrypt$1$2$3$a$b")
    assert accounts.hash_password("same") != accounts.hash_password("same")  # salt


def test_email_and_password_rules():
    assert accounts.normalize_email("  Ola@Example.COM ") == "ola@example.com"
    assert accounts.valid_email("a@b.no") and not accounts.valid_email("nope")
    assert accounts.password_problem("short") and accounts.password_problem("x" * 300)
    assert accounts.password_problem("long enough") is None


def test_reset_token_is_single_use_and_expires():
    secret, h = "s3cret", accounts.hash_password("old password")
    token = accounts.make_reset_token(secret, 7, h, now=1000)
    assert accounts.check_reset_token(secret, token, h, now=1500)
    assert not accounts.check_reset_token(secret, token, h, now=1000 + 3601)  # utløpt
    assert not accounts.check_reset_token(secret, token, "new-hash", now=1500)  # passord byttet
    assert not accounts.check_reset_token("other", token, h, now=1500)
    assert not accounts.check_reset_token(secret, "bad", h)
    assert accounts.parse_reset_token(token)[0] == 7


def test_plan_limits_and_allowed_seconds(settings):
    free = accounts.plan_limits(settings, "free")
    pro = accounts.plan_limits(settings, "pro")
    assert free.monthly_minutes == 30 and not free.visual_mode
    assert pro.monthly_minutes == 300 and pro.visual_mode
    assert accounts.allowed_seconds(settings, free, 30 * 60) == 30 * 60
    assert accounts.allowed_seconds(settings, free, 5 * 60) == 5 * 60
    assert accounts.allowed_seconds(settings, free, -60) == 0
    assert accounts.allowed_seconds(settings, pro, 10_000 * 60) == 180 * 60


def test_webhook_signature():
    payload = b'{"id": "evt_1", "type": "x"}'
    header = billing.sign_webhook(payload, "sec", ts=1000)
    assert billing.verify_webhook(payload, header, "sec", now=1100)["id"] == "evt_1"
    with pytest.raises(billing.BillingError):
        billing.verify_webhook(payload, header, "other", now=1100)
    with pytest.raises(billing.BillingError):
        billing.verify_webhook(payload, header, "sec", now=5000)  # for gammel
    with pytest.raises(billing.BillingError):
        billing.verify_webhook(payload, "nonsense", "sec")
    with pytest.raises(billing.BillingError):
        billing.verify_webhook(payload + b" ", header, "sec", now=1100)


def test_plan_for_subscription():
    def sub(status: str, price: str = "price_pro") -> dict[str, Any]:
        return {"status": status, "items": {"data": [{"price": {"id": price}}]}}

    pro, studio = ["price_pro", "price_pro_old"], ["price_studio"]
    assert billing.plan_for_subscription(sub("active"), pro, studio) == "pro"
    assert billing.plan_for_subscription(sub("trialing"), pro) == "pro"
    assert billing.plan_for_subscription(sub("canceled"), pro, studio) == "free"
    assert billing.plan_for_subscription(sub("unpaid"), pro) == "free"
    assert billing.plan_for_subscription(sub("active", "price_other"), pro, studio) == "free"
    # Kunder på den gamle tilbudsprisen beholder Pro.
    assert billing.plan_for_subscription(sub("active", "price_pro_old"), pro, studio) == "pro"
    assert billing.plan_for_subscription(sub("active", "price_studio"), pro, studio) == "studio"
    assert billing.plan_for_subscription(sub("canceled", "price_studio"), pro, studio) == "free"


def test_price_ids_and_studio_limits(settings):
    s = settings.model_copy(update={"stripe_price_pro": " price_new , price_old ,"})
    assert s.price_ids("pro") == ["price_new", "price_old"] and s.price_ids("studio") == []
    studio = accounts.plan_limits(s, "studio")
    pro = accounts.plan_limits(s, "pro")
    free = accounts.plan_limits(s, "free")
    assert studio.monthly_minutes == 1200 and studio.max_active_jobs == 3
    assert studio.priority < pro.priority < free.priority and studio.priority_queue
    assert pro.price_label == "$9 / month" and pro.regular_price_label == "$15 / month"
    no_offer = s.model_copy(update={"plan_pro_regular_price_label": ""})
    assert accounts.plan_limits(no_offer, "pro").regular_price_label is None


def test_stripe_client_requests():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/checkout/sessions"):
            return httpx.Response(200, json={"client_secret": "cs_test_1_secret"})
        if request.url.path.endswith("/billing_portal/sessions"):
            return httpx.Response(400, json={"error": {"message": "No such customer"}})
        return httpx.Response(404)

    client = billing.StripeClient(
        "sk_test_x", http=httpx.Client(transport=httpx.MockTransport(handler))
    )
    url = client.create_checkout(
        price_id="price_pro",
        user_id=5,
        email="a@b.no",
        customer_id=None,
        return_url="https://s/ok?session_id={CHECKOUT_SESSION_ID}",
    )
    assert url == "cs_test_1_secret"
    form = dict(httpx.QueryParams(seen[0].content.decode()))
    assert form["mode"] == "subscription" and form["client_reference_id"] == "5"
    assert form["line_items[0][price]"] == "price_pro" and form["customer_email"] == "a@b.no"
    assert seen[0].headers["authorization"].startswith("Basic ")
    with pytest.raises(billing.BillingError, match="No such customer"):
        client.create_portal(customer_id="cus_x", return_url="https://s")


def test_send_mail_without_smtp_logs(settings, caplog):
    assert send_mail(settings, "a@b.no", "Hi", "link") is False
    assert any("SMTP not configured" in r.message for r in caplog.records)


@pytest.mark.parametrize(
    "update",
    [
        {"resend_api_key": SecretStr("re_key")},
        {
            "smtp_host": "smtp.resend.com",
            "smtp_user": "resend",
            "smtp_password": SecretStr("re_key"),
        },
    ],
)
def test_send_mail_with_resend_http(settings, monkeypatch, update):
    """Resend går over HTTPS, også når SMTP_HOST er smtp.resend.com (SMTP er sperret på Railway)."""
    from core import mail

    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"id": "e1"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    real = mail._send_with_resend
    monkeypatch.setattr(mail, "_send_with_resend", lambda *a, **k: real(*a, **k, client=client))
    monkeypatch.setattr("smtplib.SMTP_SSL", lambda *a, **k: pytest.fail("skal ikke bruke SMTP"))
    s = settings.model_copy(update={"mail_from": "Snipt <noreply@x.no>", **update})
    assert send_mail(s, "a@b.no", "Hi", "link") is True
    assert seen["auth"] == "Bearer re_key"
    assert seen["body"] == {
        "from": "Snipt <noreply@x.no>",
        "to": ["a@b.no"],
        "subject": "Hi",
        "text": "link",
    }


def test_send_mail_resend_error(settings, caplog):
    from core import mail

    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(403, text="no")))
    s = settings.model_copy(update={"resend_api_key": SecretStr("re_key")})
    assert mail._send_with_resend(s, "re_key", "a@b.no", "Hi", "x", client=client) is False
    assert any("could not send" in r.message for r in caplog.records)


def test_send_mail_with_smtp(settings, monkeypatch):
    sent: list[Any] = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("smtp.example.com", 587)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self, context):
            sent.append("tls")

        def login(self, user, pw):
            sent.append(("login", user, pw))

        def send_message(self, msg):
            sent.append(msg["To"])

    monkeypatch.setattr("smtplib.SMTP", FakeSMTP)
    s = settings.model_copy(
        update={
            "smtp_host": "smtp.example.com",
            "smtp_user": "u",
            "smtp_password": SecretStr("p"),
        }
    )
    assert send_mail(s, "a@b.no", "Hi", "body") is True
    assert sent == ["tls", ("login", "u", "p"), "a@b.no"]


# --- API --------------------------------------------------------------------


class FakeStripe:
    def __init__(self) -> None:
        self.checkouts: list[dict[str, Any]] = []
        self.portals: list[str] = []
        # Abonnementer slik Stripe ser dem nå. Mangler et, brukes hendelsen som den er.
        self.subscriptions: dict[str, dict[str, Any]] = {}

    def get_subscription(self, subscription_id: str) -> dict[str, Any]:
        if subscription_id not in self.subscriptions:
            raise billing.BillingError("ukjent abonnement")
        return self.subscriptions[subscription_id]

    def create_checkout(self, **kw: Any) -> str:
        self.checkouts.append(kw)
        return "cs_test_secret"

    def create_portal(self, *, customer_id: str, return_url: str) -> str:
        self.portals.append(customer_id)
        return "https://billing.stripe.com/p/test"


@pytest.fixture
def acc_settings(migrated_settings: Settings) -> Settings:
    return migrated_settings.model_copy(
        update={
            "accounts_enabled": True,
            "stripe_secret_key": SecretStr("sk_test_x"),
            "stripe_webhook_secret": SecretStr(WEBHOOK_SECRET),
            "stripe_price_pro": "price_pro",
            "stripe_price_topup": "price_topup",
            "stripe_price_studio": "price_studio",
            "stripe_publishable_key": "pk_test_x",
            "public_base_url": "https://snipt.example",
        }
    )


@pytest.fixture
def stripe() -> FakeStripe:
    return FakeStripe()


@pytest.fixture
def app(acc_settings, stripe):
    app = create_app(acc_settings, dispatcher=RecordingDispatcher())
    app.state.stripe_factory = lambda: stripe
    return app


def new_client(app) -> TestClient:
    # https, så Secure-cookien sendes tilbake
    return TestClient(app, base_url="https://testserver")


def signup(c: TestClient, email: str = "ola@example.com", pw: str = "hemmelig123") -> dict:
    r = c.post("/api/auth/register", json={"email": email, "password": pw})
    assert r.status_code == 201, r.text
    return r.json()


def add_job(
    settings: Settings, user_email: str, minutes: float, status: str = JobStatus.SUCCEEDED
) -> str:
    with session_scope(settings.database_url) as s:
        user = repo.get_user_by_email(s, user_email)
        job = repo.create_job(
            s,
            source_type="url",
            source_url="https://example.com/v",
            subtitle_style="bold",
            user_id=user.id,
            duration_seconds=minutes * 60,
            status=status,
        )
        return job.id


def test_accounts_disabled_by_default(client):
    assert (
        client.post(
            "/api/auth/register", json={"email": "a@b.no", "password": "x" * 10}
        ).status_code
        == 404
    )
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/config").json()["accounts"] is False


def test_register_login_logout(app):
    c = new_client(app)
    me = signup(c, "  Ola@Example.com ")
    assert me["email"] == "ola@example.com" and me["plan"]["name"] == "free"
    assert me["minutes_left"] == 30 and me["can_upgrade"] is True
    cookie = c.cookies.get("snipt_session")
    assert cookie
    assert c.get("/api/me").json()["email"] == "ola@example.com"

    with session_scope(app.state.settings.database_url) as s:
        user = repo.get_user_by_email(s, "ola@example.com")
        assert user.password_hash.startswith("scrypt$")
        # bare hashen av tokenet lagres
        assert repo.user_for_session(s, accounts.token_hash(cookie)) is not None

    assert c.post("/api/auth/logout").status_code == 204
    assert c.get("/api/me").status_code == 401

    other = new_client(app)
    bad = other.post(
        "/api/auth/login", json={"email": "ola@example.com", "password": "feil-passord"}
    )
    assert bad.status_code == 401 and "Wrong email or password" in bad.json()["error"]["message"]
    assert (
        other.post(
            "/api/auth/login", json={"email": "nobody@x.no", "password": "whatever1"}
        ).status_code
        == 401
    )
    ok = other.post("/api/auth/login", json={"email": "OLA@example.com", "password": "hemmelig123"})
    assert ok.status_code == 200 and other.get("/api/me").status_code == 200


def test_session_cookie_flags(app):
    c = new_client(app)
    r = c.post("/api/auth/register", json={"email": "a@b.no", "password": "hemmelig123"})
    header = r.headers["set-cookie"].lower()
    assert "httponly" in header and "secure" in header and "samesite=lax" in header


def test_register_validation(app):
    c = new_client(app)
    assert (
        c.post("/api/auth/register", json={"email": "nope", "password": "hemmelig123"}).status_code
        == 400
    )
    weak = c.post("/api/auth/register", json={"email": "a@b.no", "password": "kort"})
    assert weak.status_code == 400 and "at least 8" in weak.json()["error"]["message"]
    signup(c, "a@b.no")
    dup = new_client(app).post(
        "/api/auth/register", json={"email": "A@b.no", "password": "hemmelig123"}
    )
    assert dup.status_code == 409


def test_login_is_rate_limited(app):
    c = new_client(app)
    signup(c, "a@b.no")
    codes = [
        c.post("/api/auth/login", json={"email": "a@b.no", "password": "wrong-pass"}).status_code
        for _ in range(9)
    ]
    assert codes[:8] == [401] * 8 and codes[8] == 429


def test_expired_session_is_rejected(app):
    c = new_client(app)
    signup(c)
    with session_scope(app.state.settings.database_url) as s:
        from db.models import AuthSession

        for auth in s.query(AuthSession).all():
            auth.expires_at = datetime(2020, 1, 1, tzinfo=UTC)
    assert c.get("/api/me").status_code == 401
    with session_scope(app.state.settings.database_url) as s:
        assert repo.delete_expired_sessions(s) == 1  # ryddes av den timevise oppryddingen


def test_csrf_blocks_cross_site_posts(app):
    c = new_client(app)
    r = c.post(
        "/api/auth/register",
        json={"email": "a@b.no", "password": "hemmelig123"},
        headers={"Origin": "https://evil.example"},
    )
    assert r.status_code == 403
    r = c.post(
        "/api/auth/register",
        json={"email": "a@b.no", "password": "hemmelig123"},
        headers={"Sec-Fetch-Site": "cross-site"},
    )
    assert r.status_code == 403
    ok = c.post(
        "/api/auth/register",
        json={"email": "a@b.no", "password": "hemmelig123"},
        headers={"Origin": "https://testserver"},
    )
    assert ok.status_code == 201


def test_jobs_require_login_and_belong_to_owner(app):
    anon = new_client(app)
    r = anon.post("/api/jobs", data={"url": "https://example.com/v", "rights_confirmed": "1"})
    assert r.status_code == 401 and "log in" in r.json()["error"]["message"]

    ola = new_client(app)
    signup(ola, "ola@example.com")
    r = ola.post("/api/jobs", data={"url": "https://example.com/v", "rights_confirmed": "1"})
    assert r.status_code == 202, r.text
    job_id = r.json()["id"]
    assert ola.get(f"/api/jobs/{job_id}").status_code == 200
    assert [j["id"] for j in ola.get("/api/me/jobs").json()] == [job_id]

    kari = new_client(app)
    signup(kari, "kari@example.com")
    assert kari.get(f"/api/jobs/{job_id}").status_code == 404
    assert anon.get(f"/api/jobs/{job_id}").status_code == 404
    assert kari.get("/api/me/jobs").json() == []
    assert (
        kari.post(
            f"/api/jobs/{job_id}/clips/1/rerender", json={"subtitle_style": "clean"}
        ).status_code
        == 404
    )


def test_quota(app):
    s = app.state.settings
    c = new_client(app)
    signup(c)
    add_job(s, "ola@example.com", 20)
    add_job(s, "ola@example.com", 50, status=JobStatus.FAILED)  # teller ikke
    me = c.get("/api/me").json()
    assert me["used_minutes"] == 20 and me["minutes_left"] == 10

    add_job(s, "ola@example.com", 10)
    r = c.post("/api/jobs", data={"url": "https://example.com/v", "rights_confirmed": "1"})
    assert r.status_code == 402 and "30 minutes" in r.json()["error"]["message"]
    assert "Upgrade" in r.json()["error"]["message"]


def test_one_active_job_on_free(app):
    c = new_client(app)
    signup(c)
    assert (
        c.post(
            "/api/jobs", data={"url": "https://example.com/a", "rights_confirmed": "1"}
        ).status_code
        == 202
    )
    r = c.post("/api/jobs", data={"url": "https://example.com/b", "rights_confirmed": "1"})
    assert r.status_code == 429


def test_visual_mode_is_pro_only(app):
    app.state.settings = app.state.settings.model_copy(update={"gemini_api_key": SecretStr("g")})
    c = new_client(app)
    signup(c)
    r = c.post(
        "/api/jobs",
        data={"url": "https://example.com/v", "rights_confirmed": "1", "visual_mode": "1"},
    )
    assert r.status_code == 402 and "Pro" in r.json()["error"]["message"]


def test_upload_longer_than_quota(app, short_video):
    """Opplasting som er lengre enn det som er igjen, gir en tydelig melding med en gang."""
    s = app.state.settings
    c = new_client(app)
    signup(c)
    add_job(s, "ola@example.com", 29.95)  # 3 sekunder igjen, men minimum er 5
    r = c.post("/api/jobs", data={"url": "https://example.com/v", "rights_confirmed": "1"})
    assert r.status_code == 402

    c2 = new_client(app)
    signup(c2, "kari@example.com")
    add_job(s, "kari@example.com", 29.9)  # 6 s igjen, videoen er 8 s
    with short_video.open("rb") as fh:
        r = c2.post(
            "/api/jobs", data={"rights_confirmed": "1"}, files={"file": ("a.mp4", fh, "video/mp4")}
        )
    assert r.status_code == 400 and "Upgrade" in r.json()["error"]["message"]


def test_password_reset_flow(app, monkeypatch):
    mails: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "api.auth.send_mail", lambda settings, to, subject, body: mails.append((to, body))
    )
    c = new_client(app)
    signup(c, "ola@example.com", "gammelt-passord")

    anon = new_client(app)
    for email in ("ola@example.com", "ukjent@example.com"):
        r = anon.post("/api/auth/forgot", json={"email": email})
        assert r.status_code == 202  # samme svar uansett
    assert len(mails) == 1 and mails[0][0] == "ola@example.com"
    link = next(line for line in mails[0][1].splitlines() if "reset.html?token=" in line)
    assert link.startswith("https://snipt.example/reset.html")
    token = link.split("token=")[1]

    weak = anon.post("/api/auth/reset", json={"token": token, "password": "kort"})
    assert weak.status_code == 400
    r = anon.post("/api/auth/reset", json={"token": token, "password": "nytt-passord"})
    assert r.status_code == 200 and anon.get("/api/me").status_code == 200
    # gamle økter er logget ut, og lenken kan ikke brukes igjen
    assert c.get("/api/me").status_code == 401
    again = anon.post("/api/auth/reset", json={"token": token, "password": "tredje-passord"})
    assert again.status_code == 400
    assert (
        anon.post(
            "/api/auth/reset", json={"token": "1.2.3", "password": "tredje-passord"}
        ).status_code
        == 400
    )
    fresh = new_client(app)
    assert (
        fresh.post(
            "/api/auth/login", json={"email": "ola@example.com", "password": "nytt-passord"}
        ).status_code
        == 200
    )


def test_delete_account(app):
    s = app.state.settings
    c = new_client(app)
    signup(c)
    job_id = add_job(s, "ola@example.com", 1)
    assert c.post("/api/me/delete", json={"password": "feil-passord"}).status_code == 401
    assert c.post("/api/me/delete", json={"password": "hemmelig123"}).status_code == 204
    assert c.get("/api/me").status_code == 401
    with session_scope(s.database_url) as db:
        assert repo.get_user_by_email(db, "ola@example.com") is None
        assert db.get(Job, job_id) is None


def test_checkout_and_portal(app, stripe):
    c = new_client(app)
    me = signup(c)
    assert me["can_manage_billing"] is False
    r = c.post("/api/billing/checkout")
    assert r.json() == {"client_secret": "cs_test_secret"}
    kw = stripe.checkouts[0]
    assert kw["price_id"] == "price_pro" and kw["email"] == "ola@example.com"
    assert kw["return_url"] == (
        "https://snipt.example/account.html?upgraded=1&session_id={CHECKOUT_SESSION_ID}"
    )
    assert c.post("/api/billing/portal").status_code == 409
    assert new_client(app).post("/api/billing/checkout").status_code == 401


def _webhook(c: TestClient, event: dict[str, Any], secret: str = WEBHOOK_SECRET):
    payload = json.dumps(event).encode()
    return c.post(
        "/api/billing/webhook",
        content=payload,
        headers={
            "Stripe-Signature": billing.sign_webhook(payload, secret),
            "Content-Type": "application/json",
            "Origin": "https://stripe.com",  # webhooken er unntatt CSRF-sjekken
        },
    )


def test_webhooks_upgrade_and_downgrade(app, stripe):
    s = app.state.settings
    c = new_client(app)
    signup(c)
    with session_scope(s.database_url) as db:
        uid = repo.get_user_by_email(db, "ola@example.com").id

    assert _webhook(c, {"type": "checkout.session.completed"}, secret="wrong").status_code == 400

    r = _webhook(
        c,
        {
            "id": "evt_1",
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "client_reference_id": str(uid),
                    "customer": "cus_1",
                    "subscription": "sub_1",
                    "payment_status": "paid",
                }
            },
        },
    )
    assert r.status_code == 200
    me = c.get("/api/me").json()
    assert me["plan"]["name"] == "pro" and me["minutes_left"] == 300
    assert me["can_upgrade"] is False and me["can_manage_billing"] is True
    assert c.post("/api/billing/portal").json()["url"].startswith("https://billing.stripe.com")
    assert c.post("/api/billing/checkout").status_code == 409

    period_end = int(time.time()) + 30 * 86400
    sub = {
        "id": "sub_1",
        "customer": "cus_1",
        "status": "active",
        "items": {"data": [{"price": {"id": "price_pro"}, "current_period_end": period_end}]},
    }
    _webhook(c, {"id": "evt_2", "type": "customer.subscription.updated", "data": {"object": sub}})
    me = c.get("/api/me").json()
    assert me["subscription_status"] == "active" and me["renews_at"]

    sub = {**sub, "status": "past_due"}
    _webhook(c, {"id": "evt_3", "type": "customer.subscription.updated", "data": {"object": sub}})
    assert c.get("/api/me").json()["plan"]["name"] == "pro"  # Stripe prøver betalingen på nytt

    sub = {**sub, "status": "canceled"}
    _webhook(c, {"id": "evt_4", "type": "customer.subscription.deleted", "data": {"object": sub}})
    assert c.get("/api/me").json()["plan"]["name"] == "free"

    # ukjent kunde og ukjente hendelser ignoreres uten feil
    assert (
        _webhook(
            c, {"type": "customer.subscription.updated", "data": {"object": {"customer": "cus_x"}}}
        ).status_code
        == 200
    )
    assert _webhook(c, {"type": "invoice.paid", "data": {"object": {}}}).status_code == 200
    assert (
        _webhook(
            c,
            {
                "type": "checkout.session.completed",
                "data": {"object": {"client_reference_id": "999"}},
            },
        ).status_code
        == 200
    )


def _make_pro(c: TestClient, app) -> int:
    with session_scope(app.state.settings.database_url) as db:
        uid = repo.get_user_by_email(db, "ola@example.com").id
    event = {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "mode": "subscription",
                "client_reference_id": str(uid),
                "customer": "cus_1",
                "payment_status": "paid",
            }
        },
    }
    assert _webhook(c, event).status_code == 200
    return uid


def _topup_event(uid: int, session_id: str, paid: str = "paid") -> dict[str, Any]:
    return {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": session_id,
                "mode": "payment",
                "client_reference_id": str(uid),
                "customer": "cus_1",
                "payment_status": paid,
                "metadata": {"kind": "topup"},
            }
        },
    }


def test_buy_extra_minutes(app, stripe):
    s = app.state.settings
    c = new_client(app)
    signup(c)
    # Gratisbrukere oppgraderer i stedet for å kjøpe minutter.
    assert c.get("/api/me").json()["can_buy_minutes"] is False
    assert c.post("/api/billing/topup").status_code == 409

    uid = _make_pro(c, app)
    me = c.get("/api/me").json()
    assert me["can_buy_minutes"] is True and me["total_minutes"] == 300

    assert c.post("/api/billing/topup").json() == {"client_secret": "cs_test_secret"}
    kw = stripe.checkouts[-1]
    assert kw["price_id"] == "price_topup" and kw["topup"] is True
    assert kw["return_url"] == (
        "https://snipt.example/account.html?topup=1&session_id={CHECKOUT_SESSION_ID}"
    )

    # Kjøpet blir ikke Pro-oppgradering, men 100 ekstra minutter, og teller bare én gang.
    assert _webhook(c, _topup_event(uid, "cs_1")).status_code == 200
    assert _webhook(c, _topup_event(uid, "cs_1")).status_code == 200
    assert _webhook(c, _topup_event(uid, "cs_2", paid="unpaid")).status_code == 200
    me = c.get("/api/me").json()
    assert me["extra_minutes"] == 100 and me["total_minutes"] == 400
    assert me["minutes_left"] == 400 and me["plan"]["name"] == "pro"

    # Når alt er brukt, peker feilmeldingen til ekstraminuttene.
    add_job(s, "ola@example.com", 400)
    r = c.post("/api/jobs", data={"url": "https://example.com/v", "rights_confirmed": "1"})
    assert r.status_code == 402
    msg = r.json()["error"]["message"]
    assert "400 minutes" in msg and "Add 100 minutes" in msg


def test_studio_checkout_and_webhook(app, stripe):
    s = app.state.settings
    c = new_client(app)
    signup(c)
    assert c.get("/api/me").json()["upgrade_options"] == ["pro", "studio"]
    r = c.post("/api/billing/checkout", json={"plan": "studio"})
    assert r.status_code == 200
    assert stripe.checkouts[-1]["price_id"] == "price_studio"
    assert stripe.checkouts[-1]["plan"] == "studio"
    assert c.post("/api/billing/checkout", json={"plan": "gull"}).status_code == 422

    with session_scope(s.database_url) as db:
        uid = repo.get_user_by_email(db, "ola@example.com").id
    event = {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "mode": "subscription",
                "client_reference_id": str(uid),
                "customer": "cus_s",
                "payment_status": "paid",
                "metadata": {"plan": "studio"},
            }
        },
    }
    assert _webhook(c, event).status_code == 200
    me = c.get("/api/me").json()
    assert me["plan"]["name"] == "studio" and me["total_minutes"] == 1200
    assert me["upgrade_options"] == [] and me["can_buy_minutes"] is True
    # Bytte plan skjer i Stripe-portalen, ikke via en ny checkout.
    assert c.post("/api/billing/checkout", json={"plan": "pro"}).status_code == 409

    # Studio kan ha flere videoer i gang samtidig.
    add_job(s, "ola@example.com", 1, status=JobStatus.RUNNING)
    add_job(s, "ola@example.com", 1, status=JobStatus.QUEUED)
    r = c.post("/api/jobs", data={"url": "https://example.com/v", "rights_confirmed": "1"})
    assert r.status_code == 202, r.text


def test_studio_hidden_without_price(app):
    s = app.state.settings.model_copy(update={"stripe_price_studio": None})
    c = new_client(create_app(s, dispatcher=RecordingDispatcher()))
    assert [p["name"] for p in c.get("/api/config").json()["plans"]] == ["free", "pro"]
    signup(c)
    assert c.get("/api/me").json()["upgrade_options"] == ["pro"]
    assert c.post("/api/billing/checkout", json={"plan": "studio"}).status_code == 404


def test_topup_not_offered_without_price(app):
    s = app.state.settings
    app2 = create_app(
        s.model_copy(update={"stripe_price_topup": None}), dispatcher=RecordingDispatcher()
    )
    c = new_client(app2)
    signup(c)
    assert c.post("/api/billing/topup").status_code == 404
    assert c.get("/api/config").json()["topup"] is None


def test_subscription_found_by_metadata(app):
    s = app.state.settings
    c = new_client(app)
    signup(c)
    with session_scope(s.database_url) as db:
        uid = repo.get_user_by_email(db, "ola@example.com").id
    sub = {
        "id": "sub_9",
        "customer": "cus_9",
        "status": "trialing",
        "metadata": {"user_id": str(uid)},
        "current_period_end": int(time.time()) + 86400,
        "items": {"data": [{"price": {"id": "price_pro"}}]},
    }
    _webhook(c, {"type": "customer.subscription.created", "data": {"object": sub}})
    with session_scope(s.database_url) as db:
        user = db.get(User, uid)
        assert user.plan == "pro" and user.stripe_customer_id == "cus_9"


def test_cannot_delete_account_with_active_subscription(app):
    s = app.state.settings
    c = new_client(app)
    signup(c)
    with session_scope(s.database_url) as db:
        user = repo.get_user_by_email(db, "ola@example.com")
        user.plan, user.subscription_status = "pro", "active"
    r = c.post("/api/me/delete", json={"password": "hemmelig123"})
    assert r.status_code == 409 and "Manage billing" in r.json()["error"]["message"]


def test_public_config_lists_plans(app):
    cfg = new_client(app).get("/api/config").json()
    assert cfg["accounts"] is True and cfg["billing"] is True
    assert [p["name"] for p in cfg["plans"]] == ["free", "pro", "studio"]
    pro = cfg["plans"][1]
    assert pro["price_label"] == "$9 / month" and pro["regular_price_label"] == "$15 / month"
    assert "sk_test" not in json.dumps(cfg) and "whsec" not in json.dumps(cfg)


def test_billing_disabled_without_keys(migrated_settings):
    s = migrated_settings.model_copy(update={"accounts_enabled": True})
    assert not s.billing_enabled
    c = new_client(create_app(s, dispatcher=RecordingDispatcher()))
    me = signup(c)
    assert me["can_upgrade"] is False
    assert c.post("/api/billing/checkout").status_code == 404
    assert c.post("/api/billing/webhook", content=b"{}").status_code == 404


def test_worker_limits_video_length_to_quota(acc_settings):
    from worker.tasks import _settings_for_user

    with session_scope(acc_settings.database_url) as s:
        user = User(email="w@x.no", password_hash="x")
        s.add(user)
        s.flush()
        repo.create_job(
            s,
            source_type="url",
            subtitle_style="bold",
            user_id=user.id,
            duration_seconds=25 * 60,
            status=JobStatus.SUCCEEDED,
        )
        job = repo.create_job(s, source_type="url", subtitle_style="bold", user_id=user.id)
        limited = _settings_for_user(s, acc_settings, job)
        assert limited.max_video_seconds == 5 * 60
        anon = repo.create_job(s, source_type="url", subtitle_style="bold")
        assert _settings_for_user(s, acc_settings, anon) is acc_settings
        user.plan = "pro"
        assert _settings_for_user(s, acc_settings, job).max_video_seconds == 180 * 60


def test_csrf_allows_configured_frontend(migrated_settings):
    s = migrated_settings.model_copy(
        update={
            "accounts_enabled": True,
            "allowed_origins": "https://snipt.vercel.app, https://snipt.no",
        }
    )
    assert s.trusted_origin_hosts >= {"snipt.vercel.app", "snipt.no", "localhost:8000"}
    c = new_client(create_app(s, dispatcher=RecordingDispatcher()))
    body = {"email": "a@b.no", "password": "hemmelig123"}
    ok = c.post("/api/auth/register", json=body, headers={"Origin": "https://snipt.vercel.app"})
    assert ok.status_code == 201
    bad = c.post("/api/auth/login", json=body, headers={"Origin": "https://evil.example"})
    assert bad.status_code == 403


def test_queue_priority_follows_plan(acc_settings, monkeypatch):
    from worker import tasks

    sent: list[int] = []
    monkeypatch.setattr(
        tasks.process_job, "apply_async", lambda args, priority: sent.append(priority)
    )
    with session_scope(acc_settings.database_url) as db:
        for email, plan in (("f@x.no", "free"), ("p@x.no", "pro"), ("s@x.no", "studio")):
            db.add(User(email=email, password_hash="x", plan=plan))
    ids = [
        add_job(acc_settings, e, 1, status=JobStatus.QUEUED) for e in ("f@x.no", "p@x.no", "s@x.no")
    ]
    for job_id in ids:
        tasks.enqueue_job(job_id, acc_settings)
    assert sent == [6, 3, 0]


def test_free_plan_watermark(app):
    from db.models import Plan
    from worker.tasks import _watermark_settings

    settings = app.state.settings
    c = new_client(app)
    assert c.get("/api/config").json()["watermark_free_plan"] is True
    signup(c)
    with session_scope(settings.database_url) as s:
        user = s.query(User).filter_by(email="ola@example.com").one()
        assert _watermark_settings(s, settings, user.id).watermark is True
        user.plan = Plan.PRO
        s.flush()
        assert _watermark_settings(s, settings, user.id).watermark is False


def test_late_stale_event_does_not_revive_plan(app, stripe):
    """En gammel «active»-hendelse som kommer etter oppsigelsen skal ikke gi Pro igjen."""
    c = new_client(app)
    signup(c)
    with session_scope(app.state.settings.database_url) as s:
        user = repo.get_user_by_email(s, "ola@example.com")
        assert user is not None
        user.stripe_customer_id = "cus_9"
    stale = {
        "id": "sub_9",
        "customer": "cus_9",
        "status": "active",
        "items": {"data": [{"price": {"id": "price_pro"}}]},
    }
    stripe.subscriptions["sub_9"] = {**stale, "status": "canceled"}
    _webhook(c, {"id": "evt_9", "type": "customer.subscription.updated", "data": {"object": stale}})
    assert c.get("/api/me").json()["plan"]["name"] == "free"
    stripe.subscriptions["sub_9"] = stale
    _webhook(
        c, {"id": "evt_10", "type": "customer.subscription.updated", "data": {"object": stale}}
    )
    assert c.get("/api/me").json()["plan"]["name"] == "pro"


def test_checkout_options_sent_to_stripe():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"client_secret": "cs_1_secret", "id": "sub_1"})

    client = billing.StripeClient(
        "sk_test_x", http=httpx.Client(transport=httpx.MockTransport(handler))
    )
    kw: dict[str, Any] = {
        "price_id": "price_x",
        "user_id": 5,
        "email": "a@b.no",
        "customer_id": "cus_1",
        "return_url": "https://s/account.html?session_id={CHECKOUT_SESSION_ID}",
    }
    assert client.create_checkout(**kw, topup=True) == "cs_1_secret"
    client.create_checkout(**kw)
    topup = dict(httpx.QueryParams(seen[0].content.decode()))
    sub = dict(httpx.QueryParams(seen[1].content.decode()))
    # Checkout Studio-innstillingene
    for form in (topup, sub):
        assert form["ui_mode"] == "form"
        assert form["billing_address_collection"] == "auto"
        assert form["phone_number_collection[enabled]"] == "false"
        assert form["automatic_tax[enabled]"] == "false"
        assert form["submit_type"] == "auto"
        assert form["name_collection[individual][enabled]"] == "true"
        assert form["name_collection[individual][optional]"] == "true"
        assert form["saved_payment_method_options[payment_method_save]"] == "enabled"
        assert form["integration_identifier"] == "custom_embedded_web_0002"
        assert form["return_url"] == kw["return_url"]
        assert "success_url" not in form and "cancel_url" not in form
    assert topup["mode"] == "payment" and "payment_method_collection" not in topup
    assert topup["invoice_creation[enabled]"] == "true"
    assert sub["mode"] == "subscription" and sub["payment_method_collection"] == "always"
    assert {r.headers["stripe-version"] for r in seen} == {billing.API_VERSION}
    keys = {r.headers["idempotency-key"] for r in seen}
    assert len(keys) == 2  # ny nøkkel per økt
    assert client.get_subscription("sub_1")["id"] == "sub_1"
    assert seen[2].method == "GET" and seen[2].url.path == "/v1/subscriptions/sub_1"


def test_billing_needs_publishable_key(acc_settings):
    assert acc_settings.billing_enabled
    assert not acc_settings.model_copy(update={"stripe_publishable_key": None}).billing_enabled


def test_job_done_email(app, acc_settings, monkeypatch):
    from worker import tasks

    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(
        tasks, "send_mail", lambda s, to, subject, body: sent.append((to, subject, body)) or True
    )
    c = new_client(app)
    signup(c)
    job_id = add_job(acc_settings, "ola@example.com", 5)
    with session_scope(acc_settings.database_url) as s:
        job = repo.get_job(s, job_id)
        assert job is not None
        job.title = "Episode 12: Big news"
    assert tasks.notify_job_done(acc_settings, job_id, 4) is True
    to, subject, body = sent[0]
    assert to == "ola@example.com" and subject == "Your 4 clips are ready 🎬"
    assert f"https://snipt.example/job.html?id={job_id}" in body
    assert "«Episode 12: Big news»" in body and "48 hours" in body
    # ingen e-post uten klipp, uten konto eller når det er slått av
    assert tasks.notify_job_done(acc_settings, job_id, 0) is False
    off = acc_settings.model_copy(update={"notify_job_done": False})
    assert tasks.notify_job_done(off, job_id, 3) is False
    assert tasks.notify_job_done(acc_settings, "finnes-ikke", 3) is False
    assert len(sent) == 1


def test_reply_to_is_sent_to_resend(settings):
    from core import mail

    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"id": "e1"})

    s = settings.model_copy(update={"mail_reply_to": "hello@x.no"})
    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert mail._send_with_resend(s, "re_k", "a@b.no", "Hi", "x", client=client) is True
    assert seen["reply_to"] == "hello@x.no"


def test_add_months_clamps_to_month_end():
    d = datetime(2027, 1, 31, 12, tzinfo=UTC)
    assert repo.add_months(d, 1) == datetime(2027, 2, 28, 12, tzinfo=UTC)
    assert repo.add_months(d, 13) == datetime(2028, 2, 29, 12, tzinfo=UTC)
    assert repo.add_months(d, -2) == datetime(2026, 11, 30, 12, tzinfo=UTC)


def test_period_start_follows_renewal_date():
    anchor = datetime(2027, 3, 1, tzinfo=UTC)  # fornyes den 1.
    assert repo.period_start(datetime(2027, 1, 15, tzinfo=UTC), anchor) == datetime(
        2027, 1, 1, tzinfo=UTC
    )
    anchor = datetime(2027, 3, 12, 8, tzinfo=UTC)
    now = datetime(2027, 2, 20, tzinfo=UTC)
    assert repo.period_start(now, anchor) == datetime(2027, 2, 12, 8, tzinfo=UTC)
    assert repo.period_start(datetime(2027, 2, 12, 7, tzinfo=UTC), anchor) == datetime(
        2027, 1, 12, 8, tzinfo=UTC
    )
    assert repo.period_start(now) == datetime(2027, 2, 1, tzinfo=UTC)  # gratis: kalendermåned


def _seed(s, created, minutes, kind):
    from db.models import MinuteTopup

    with session_scope(s.database_url) as db:
        user = repo.get_user_by_email(db, "bal@example.com")
        if user is None:
            user = User(email="bal@example.com", password_hash="x", plan="pro")
            db.add(user)
            db.flush()
        if kind == "topup":
            db.add(
                MinuteTopup(
                    user_id=user.id,
                    minutes=minutes,
                    stripe_session_id=f"cs_{created}",
                    created_at=created,
                )
            )
        else:
            repo.create_job(
                db,
                source_type="url",
                source_url="https://example.com/v",
                subtitle_style="bold",
                user_id=user.id,
                duration_seconds=minutes * 60,
                status=JobStatus.SUCCEEDED,
                created_at=created,
            )
        return user.id


def test_topups_last_one_month_from_purchase(app):
    """Pro fornyes den 1., 100 minutter kjøpt den 12.: kjøpet varer til den 12. neste måned."""
    s = app.state.settings
    day = lambda m, d: datetime(2027, m, d, 10, tzinfo=UTC)  # noqa: E731
    anchor = day(1, 1)
    uid = _seed(s, day(1, 12), 100, "topup")
    _seed(s, day(1, 20), 350, "job")  # 300 fra planen, 50 fra kjøpet

    def bal(now):
        with session_scope(s.database_url) as db:
            return repo.balance(db, uid, 300, anchor=anchor, now=now)

    b = bal(day(1, 25))
    assert b.plan_seconds_left == 0 and b.extra_seconds_left == 50 * 60
    assert b.extra_expires_at == day(2, 12) and b.seconds_left == 50 * 60

    # Ny periode den 1.: planen er full igjen, og de 50 kjøpte gjelder fortsatt til den 12.
    b = bal(day(2, 5))
    assert b.plan_seconds_left == 300 * 60 and b.extra_seconds_left == 50 * 60
    assert b.total_seconds == 400 * 60

    # En jobb i februar bruker planens minutter først.
    _seed(s, day(2, 6), 280, "job")
    b = bal(day(2, 7))
    assert b.plan_seconds_left == 20 * 60 and b.extra_seconds_left == 50 * 60

    # Etter den 12. er kjøpet borte, selv om det ikke ble brukt opp.
    b = bal(day(2, 13))
    assert b.topups == [] and b.seconds_left == 20 * 60

    # To kjøp: det som utløper først, brukes først.
    _seed(s, day(2, 14), 100, "topup")
    _seed(s, day(2, 20), 100, "topup")
    _seed(s, day(2, 25), 150, "job")  # 20 fra planen, så 100 + 30
    b = bal(day(2, 26))
    assert [round(left / 60) for _, _, left in b.topups] == [0, 70]
    assert b.extra_expires_at == day(3, 20)
