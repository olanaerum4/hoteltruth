"""Utsending av e-post (tilbakestilling av passord).

- Resend: med RESEND_API_KEY, eller SMTP_HOST=smtp.resend.com, sendes e-posten via
  Resends HTTP-API. Det går over vanlig HTTPS, så det virker også der utgående SMTP er
  sperret (f.eks. Railways gratis- og Hobby-planer).
- Ellers med SMTP_HOST satt: SMTP (Postmark, Mailgun, SendGrid, Gmail m.fl.).
- Uten noe av dette logges innholdet, slik at lenken kan hentes fra loggen under utvikling.
"""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage

import httpx

from core.config import Settings

RESEND_URL = "https://api.resend.com/emails"

log = logging.getLogger("klipp.mail")


def send_mail(settings: Settings, to: str, subject: str, body: str) -> bool:
    """Returnerer True hvis e-posten ble sendt."""
    resend_key = _resend_key(settings)
    if resend_key:
        return _send_with_resend(settings, resend_key, to, subject, body)
    if not settings.smtp_host:
        log.warning(
            "SMTP not configured, logging email instead",
            extra={"to": to, "subject": subject, "body": body},
        )
        return False
    msg = EmailMessage()
    msg["From"] = settings.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    if settings.mail_reply_to:
        msg["Reply-To"] = settings.mail_reply_to
    msg.set_content(body)
    context = ssl.create_default_context()
    try:
        if settings.smtp_port == 465:
            with smtplib.SMTP_SSL(
                settings.smtp_host, settings.smtp_port, context=context, timeout=20
            ) as smtp:
                _login_and_send(smtp, settings, msg)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
                if settings.smtp_starttls:
                    smtp.starttls(context=context)
                _login_and_send(smtp, settings, msg)
    except (OSError, smtplib.SMTPException) as exc:
        log.error("could not send email", extra={"error": str(exc), "subject": subject})
        return False
    return True


def _login_and_send(smtp: smtplib.SMTP, settings: Settings, msg: EmailMessage) -> None:
    if settings.smtp_user and settings.smtp_password:
        smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
    smtp.send_message(msg)


def _resend_key(settings: Settings) -> str | None:
    if settings.resend_api_key is not None:
        return settings.resend_api_key.get_secret_value()
    # Resends SMTP-passord er en vanlig API-nøkkel, så samme nøkkel virker mot HTTP-API-et.
    if (settings.smtp_host or "").lower() == "smtp.resend.com" and settings.smtp_password:
        return settings.smtp_password.get_secret_value()
    return None


def _send_with_resend(
    settings: Settings,
    key: str,
    to: str,
    subject: str,
    body: str,
    *,
    client: httpx.Client | None = None,
) -> bool:
    http = client or httpx.Client(timeout=20)
    try:
        r = http.post(
            RESEND_URL,
            headers={"Authorization": f"Bearer {key}"},
            json={
                "from": settings.mail_from,
                "to": [to],
                "subject": subject,
                "text": body,
                **({"reply_to": settings.mail_reply_to} if settings.mail_reply_to else {}),
            },
        )
    except httpx.HTTPError as exc:
        log.error("could not send email", extra={"error": type(exc).__name__, "subject": subject})
        return False
    finally:
        if client is None:
            http.close()
    if r.status_code >= 400:
        log.error(
            "could not send email",
            extra={"error": f"resend HTTP {r.status_code}: {r.text[:200]}", "subject": subject},
        )
        return False
    return True
