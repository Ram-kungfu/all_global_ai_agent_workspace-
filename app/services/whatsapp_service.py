"""
WhatsApp inbound message → agent reply → outbound send.
Maps WhatsApp phone → session. Handles text, media (ignored), status callbacks.
"""
import json
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.config import get_settings
from app.database import get_conn
from app.services import agent_service, chat_service, whatsapp_client

log = logging.getLogger(__name__)


class WhatsAppInboundError(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalise_phone(from_field: str) -> str:
    """
    Twilio sends 'whatsapp:+919876543210'. Return '+919876543210'.
    """
    if not from_field:
        return ""
    cleaned = from_field.strip()
    if cleaned.startswith("whatsapp:"):
        cleaned = cleaned[len("whatsapp:"):]
    return cleaned


def _pick_agent(phone: str) -> Optional[str]:
    """
    Decide which agent handles this phone.
    1. If session mapping exists → its agent_id
    2. Else if WHATSAPP_DEFAULT_AGENT_ID is set and exists → use it
    3. Else first active agent from DB
    Returns None if no agent available.
    """
    settings = get_settings()

    with get_conn() as conn:
        row = conn.execute(
            "SELECT agent_id FROM whatsapp_sessions WHERE phone = ?", (phone,)
        ).fetchone()
        if row:
            return row["agent_id"]

    default_id = settings.whatsapp_default_agent_id.strip()
    if default_id:
        a = agent_service.get_agent(default_id)
        if a and a.active:
            return a.id

    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM agents WHERE active = 1 ORDER BY created_at ASC LIMIT 1"
        ).fetchone()
        return row["id"] if row else None


def _get_or_create_session(phone: str, agent_id: str) -> str:
    """
    Ensure a whatsapp_sessions row + a sessions row exist. Returns session_id.
    """
    with get_conn() as conn:
        row = conn.execute(
            "SELECT session_id FROM whatsapp_sessions WHERE phone = ?", (phone,)
        ).fetchone()
        if row:
            sid = row["session_id"]
            # Update last_message_at
            conn.execute(
                "UPDATE whatsapp_sessions SET last_message_at = ? WHERE phone = ?",
                (_now(), phone),
            )
            # Ensure sessions row exists
            srow = conn.execute(
                "SELECT id FROM sessions WHERE id = ?", (sid,)
            ).fetchone()
            if srow:
                return sid

        # Create new session
        sid = f"wa_{uuid.uuid4().hex[:16]}"
        conn.execute(
            "INSERT INTO sessions (id, agent_id, channel, external_id, created_at) "
            "VALUES (?, ?, 'whatsapp', ?, ?)",
            (sid, agent_id, phone, _now()),
        )
        conn.execute(
            "INSERT OR REPLACE INTO whatsapp_sessions "
            "(phone, session_id, agent_id, last_message_at, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (phone, sid, agent_id, _now(), _now()),
        )
        return sid


def reset_session(phone: str) -> None:
    """Forget the current session for this phone — next message starts fresh."""
    with get_conn() as conn:
        conn.execute("DELETE FROM whatsapp_sessions WHERE phone = ?", (phone,))


def _detect_reset_command(text: str) -> bool:
    """Allow user to reset conversation by typing 'reset' / 'restart'."""
    t = text.strip().lower()
    return t in {"reset", "restart", "start over", "/reset", "/start", "नया", "restart karo"}


async def handle_inbound(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Main entry for Twilio webhook. `payload` is the parsed form-data.
    Returns a small dict for logging (Twilio ignores body).
    """
    # Twilio sends: From, To, Body, MessageSid, NumMedia, ProfileName, etc.
    from_raw = payload.get("From", "")
    body = (payload.get("Body") or "").strip()
    num_media = int(payload.get("NumMedia", "0") or "0")
    profile_name = (payload.get("ProfileName") or "").strip()
    msg_sid = payload.get("MessageSid", "")

    phone = _normalise_phone(from_raw)
    if not phone:
        raise WhatsAppInboundError("No 'From' number in webhook payload.")

    log.info("WhatsApp inbound: phone=%s sid=%s media=%d body=%r",
             phone, msg_sid, num_media, body[:80])

    # Handle media-only message
    if not body and num_media > 0:
        await _safe_reply(
            phone,
            "मैं अभी सिर्फ text messages पढ़ सकता हूँ। कृपया अपनी बात लिखकर भेजें। 🙏",
        )
        return {"status": "media_ignored", "phone": phone}

    if not body:
        return {"status": "empty", "phone": phone}

    # Handle reset command
    if _detect_reset_command(body):
        reset_session(phone)
        await _safe_reply(phone, "✅ नई बातचीत शुरू। बताइए, मैं कैसे मदद कर सकता हूँ?")
        return {"status": "reset", "phone": phone}

    # Pick agent
    agent_id = _pick_agent(phone)
    if not agent_id:
        await _safe_reply(
            phone,
            "क्षमा करें, अभी कोई agent उपलब्ध नहीं है। कृपया बाद में प्रयास करें।",
        )
        return {"status": "no_agent", "phone": phone}

    # Get or create session
    session_id = _get_or_create_session(phone, agent_id)

    # Prepend profile name hint (first message only) to help slot extraction
    user_text = body
    if profile_name:
        with get_conn() as conn:
            count = conn.execute(
                "SELECT COUNT(*) c FROM messages WHERE session_id = ?", (session_id,)
            ).fetchone()["c"]
        if count == 0:
            # On first message, prepend hint as a soft signal (not visible to user)
            user_text = f"[Profile: {profile_name}] {body}"

    # Call existing chat pipeline
    try:
        result = await chat_service.handle_chat(
            agent_id=agent_id,
            session_id=session_id,
            user_message=user_text,
        )
    except chat_service.ChatError as exc:
        log.error("Chat pipeline error for WhatsApp: %s", exc)
        await _safe_reply(
            phone,
            "क्षमा करें, अभी तकनीकी समस्या है। कृपया थोड़ी देर बाद प्रयास करें।",
        )
        return {"status": "chat_error", "phone": phone, "error": str(exc)}

    # Send reply on WhatsApp
    reply = result.get("reply", "").strip() or "(empty)"
    try:
        await whatsapp_client.send_whatsapp(reply, to=f"whatsapp:{phone}")
    except whatsapp_client.WhatsAppError as exc:
        log.warning("Failed to send WhatsApp reply: %s", exc)

    return {
        "status": "ok",
        "phone": phone,
        "agent_id": agent_id,
        "session_id": session_id,
        "record_id": result.get("record_id"),
        "needs_human": result.get("needs_human", False),
    }


async def _safe_reply(phone: str, text: str) -> None:
    """Send a message without raising."""
    try:
        await whatsapp_client.send_whatsapp(text, to=f"whatsapp:{phone}")
    except Exception as exc:
        log.warning("Safe reply failed: %s", exc)
