"""Async SMTP email client."""
import logging
from email.message import EmailMessage

import aiosmtplib

from app.config import get_settings

log = logging.getLogger(__name__)


class EmailError(Exception):
    pass


async def send_email(subject: str, body: str) -> None:
    """
    Send a plain-text email using configured SMTP.
    Raises EmailError on failure.
    """
    settings = get_settings()
    if not settings.email_ready():
        raise EmailError("Email is not configured (SMTP_* missing).")

    msg = EmailMessage()
    msg["From"] = settings.smtp_from_email
    msg["To"] = settings.smtp_to_email
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        await aiosmtplib.send(
            msg,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_user,
            password=settings.smtp_password,
            start_tls=True,
            timeout=20,
        )
    except (aiosmtplib.SMTPException, OSError) as exc:
        raise EmailError(f"SMTP send failed: {exc}") from exc
