"""Twilio WhatsApp client (REST via httpx, no SDK required)."""
import logging
from base64 import b64encode

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)


class WhatsAppError(Exception):
    pass


async def send_whatsapp(text: str) -> None:
    """
    Send a WhatsApp message via Twilio REST API.
    Raises WhatsAppError on failure.
    """
    settings = get_settings()
    if not settings.whatsapp_ready():
        raise WhatsAppError("WhatsApp is not configured (TWILIO_* missing).")

    sid = settings.twilio_account_sid
    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"

    auth_bytes = f"{sid}:{settings.twilio_auth_token}".encode("utf-8")
    auth_header = "Basic " + b64encode(auth_bytes).decode("ascii")

    # Twilio requires max ~1600 chars; truncate safely
    body_text = text if len(text) <= 1500 else text[:1497] + "..."

    data = {
        "From": settings.twilio_whatsapp_from,
        "To": settings.twilio_whatsapp_to,
        "Body": body_text,
    }

    try:
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(url, data=data, headers={"Authorization": auth_header})
    except httpx.HTTPError as exc:
        raise WhatsAppError(f"WhatsApp network error: {exc}") from exc

    if resp.status_code >= 300:
        raise WhatsAppError(f"Twilio returned {resp.status_code}: {resp.text[:200]}")
