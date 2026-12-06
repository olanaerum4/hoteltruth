"""Utsending av e-post (tilbakestilling av passord).

Med SMTP_HOST satt sendes e-posten via SMTP (fungerer med Resend, Postmark, Mailgun,
SendGrid, Gmail m.fl.). Uten SMTP logges innholdet, slik at lenken kan hentes fra
loggen under utvikling.
"""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage

from core.config import Settings

log = logging.getLogger("klipp.mail")


def send_mail(settings: Settings, to: str, subject: str, body: str) -> bool:
    """Returnerer True hvis e-posten ble sendt via SMTP."""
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
