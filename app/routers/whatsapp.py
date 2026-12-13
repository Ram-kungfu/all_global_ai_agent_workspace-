"""Twilio WhatsApp inbound webhook + admin helpers."""
import logging
from typing import Any, Dict

from fastapi import APIRouter, Form, Header, HTTPException, Request
from fastapi.responses import PlainTextResponse

from app.config import get_settings
from app.services import whatsapp_client, whatsapp_service

log = logging.getLogger(__name__)
router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])


@router.post("/webhook")
async def whatsapp_webhook(request: Request) -> PlainTextResponse:
    """
    Twilio calls this URL for every inbound WhatsApp message.
    Returns empty TwiML (200) — we send replies via REST API.
    """
    settings = get_settings()

    # Parse form (Twilio sends application/x-www-form-urlencoded)
    form_data = await request.form()
    params: Dict[str, str] = {k: str(v) for k, v in form_data.items()}

    # Signature verification
    if settings.whatsapp_verify_signature:
        signature = request.headers.get("X-Twilio-Signature", "")
        full_url = str(request.url)
        # ngrok may terminate SSL — reconstruct behind proxy if needed
        if request.headers.get("X-Forwarded-Proto") == "https" and not full_url.startswith("https"):
            full_url = full_url.replace("http://", "https://", 1)

        ok = whatsapp_client.verify_twilio_signature(
            auth_token=settings.twilio_auth_token,
            url=full_url,
            params=params,
            signature=signature,
        )
        if not ok:
            log.warning("Invalid Twilio signature (url=%s)", full_url)
            raise HTTPException(status_code=403, detail="Invalid signature")

    try:
        await whatsapp_service.handle_inbound(params)
    except whatsapp_service.WhatsAppInboundError as exc:
        log.warning("Inbound error: %s", exc)
        # Return 200 so Twilio doesn't retry forever
    except Exception as exc:
        log.exception("Webhook processing error: %s", exc)

    # Empty TwiML response (200 OK)
    return PlainTextResponse(
        content="<?xml version='1.0' encoding='UTF-8'?><Response></Response>",
        media_type="application/xml",
    )


@router.get("/status")
def whatsapp_status() -> Dict[str, Any]:
    s = get_settings()
    return {
        "configured": s.whatsapp_ready(),
        "alert_target_ready": s.whatsapp_alert_ready(),
        "from": s.twilio_whatsapp_from or "",
        "default_agent_id": s.whatsapp_default_agent_id or "(first active agent)",
        "verify_signature": s.whatsapp_verify_signature,
    }


@router.post("/test-send")
async def test_send(body: Dict[str, str]) -> Dict[str, Any]:
    """
    Quick test — send a WhatsApp message to TWILIO_WHATSAPP_TO.
    Body: {"message": "hello"}
    """
    text = (body.get("message") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="'message' required.")
    try:
        await whatsapp_client.send_whatsapp(text)
    except whatsapp_client.WhatsAppError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "sent", "to": "admin (TWILIO_WHATSAPP_TO)"}


@router.post("/reset-session")
async def reset_session(body: Dict[str, str]) -> Dict[str, Any]:
    """
    Reset a specific phone's WhatsApp session (admin use).
    Body: {"phone": "+919876543210"}
    """
    phone = (body.get("phone") or "").strip()
    if not phone:
        raise HTTPException(status_code=400, detail="'phone' required.")
    whatsapp_service.reset_session(phone)
    return {"status": "reset", "phone": phone}
