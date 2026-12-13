"""
Twilio WhatsApp client:
- send_whatsapp()       → outbound message (used by escalation alerts + replies)
- verify_twilio_signature() → webhook security
"""
import base64
import hashlib
import hmac
import logging

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)


class WhatsAppError(Exception):
    pass


async def send_whatsapp(text: str, to: str | None = None) -> None:
    """
    Send WhatsApp message. If `to` is None, uses TWILIO_WHATSAPP_TO (alert target).
    If `to` is provided, sends to that number (e.g. customer reply).
    Raises WhatsAppError on failure.
    """
    settings = get_settings()
    if not settings.whatsapp_ready():
        raise WhatsAppError("WhatsApp is not configured (TWILIO_* missing).")

    target = to or settings.twilio_whatsapp_to
    if not target:
        raise WhatsAppError("No 'to' number provided and TWILIO_WHATSAPP_TO is empty.")

    sid = settings.twilio_account_sid
    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"

    auth_bytes = f"{sid}:{settings.twilio_auth_token}".encode("utf-8")
    auth_header = "Basic " + base64.b64encode(auth_bytes).decode("ascii")

    body_text = text if len(text) <= 1500 else text[:1497] + "..."

    data = {
        "From": settings.twilio_whatsapp_from,
        "To": target,
        "Body": body_text,
    }

    try:
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(url, data=data, headers={"Authorization": auth_header})
    except httpx.HTTPError as exc:
        raise WhatsAppError(f"WhatsApp network error: {exc}") from exc

    if resp.status_code >= 300:
        raise WhatsAppError(f"Twilio returned {resp.status_code}: {resp.text[:200]}")


def verify_twilio_signature(
    auth_token: str,
    url: str,
    params: dict,
    signature: str,
) -> bool:
    """
    Twilio request signature verification.
    https://www.twilio.com/docs/usage/webhooks/webhooks-security
    """
    if not signature or not auth_token:
        return False

    # Twilio signature = HMAC-SHA1 of (URL + sorted POST params)
    data = url
    for key in sorted(params.keys()):
        data += key + str(params[key])

    expected = base64.b64encode(
        hmac.new(
            auth_token.encode("utf-8"),
            data.encode("utf-8"),
            hashlib.sha1,
        ).digest()
    ).decode("utf-8")

    return hmac.compare_digest(expected, signature)
