"""
Voice call endpoints:
- POST /voice/incoming       → Twilio voice webhook (returns TwiML)
- WS   /voice/media-stream   → Media stream WebSocket
- GET  /voice/calls          → call logs (dashboard)
- GET  /voice/health         → readiness check
"""
import logging
from datetime import datetime
from typing import Any, Dict, List

from fastapi import APIRouter, Query, Request, WebSocket
from fastapi.responses import JSONResponse, Response

from app.config import get_settings
from app.database import get_conn
from app.services import voice_stream_handler

log = logging.getLogger(__name__)
router = APIRouter(prefix="/voice", tags=["voice"])


@router.post("/incoming")
async def voice_incoming(request: Request) -> Response:
    """
    Twilio Voice webhook. Returns TwiML that connects to our media stream.
    Twilio will hit POST /voice/incoming when a call arrives.
    """
    settings = get_settings()
    form = await request.form()
    from_number = str(form.get("From", ""))
    to_number = str(form.get("To", ""))
    call_sid = str(form.get("CallSid", ""))

    log.info("Incoming voice call: sid=%s from=%s to=%s", call_sid, from_number, to_number)

    if not settings.voice_ready():
        # Twilio expects TwiML — say a polite message and hang up
        twiml = (
            "<?xml version='1.0' encoding='UTF-8'?>"
            "<Response><Say language='hi-IN'>"
            "क्षमा करें, फ़ोन सेवा अभी उपलब्ध नहीं है।"
            "</Say><Hangup/></Response>"
        )
        return Response(content=twiml, media_type="application/xml")

    # Build public WebSocket URL for media stream
    scheme = "wss" if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https" else "ws"
    host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    stream_url = f"{scheme}://{host}/voice/media-stream"

    # Pick agent at Twilio-time so voice_stream_handler can pass it via custom params
    agent_id = settings.voice_default_agent_id or _first_active_agent_id() or ""

    twiml = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<Response>"
        "<Say language='hi-IN'>कृपया प्रतीक्षा करें।</Say>"
        "<Connect>"
        f"<Stream url='{stream_url}'>"
        f"<Parameter name='agent_id' value='{agent_id}'/>"
        f"<Parameter name='from' value='{from_number}'/>"
        f"<Parameter name='to' value='{to_number}'/>"
        "</Stream>"
        "</Connect>"
        "</Response>"
    )
    return Response(content=twiml, media_type="application/xml")


@router.websocket("/media-stream")
async def voice_media_stream(websocket: WebSocket):
    await voice_stream_handler.handle_media_stream(websocket)


@router.get("/calls")
def list_calls(limit: int = Query(default=50, ge=1, le=500)) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, call_sid, session_id, agent_id, from_number, to_number, "
            "status, turn_count, duration_sec, recording_url, error, created_at, ended_at "
            "FROM call_logs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/calls/{call_sid}")
def get_call(call_sid: str) -> Dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM call_logs WHERE call_sid = ?", (call_sid,)
        ).fetchone()
    if not row:
        return JSONResponse(status_code=404, content={"detail": "Call not found"})
    return dict(row)


@router.get("/health")
def voice_health() -> Dict[str, Any]:
    s = get_settings()
    return {
        "voice_enabled": s.voice_enabled,
        "voice_ready": s.voice_ready(),
        "twilio_voice_number": s.twilio_voice_number or "",
        "elevenlabs_configured": bool(s.elevenlabs_api_key and s.elevenlabs_voice_id),
        "whisper_model": s.whisper_model,
        "human_transfer": bool(s.voice_human_transfer_number),
        "default_agent_id": s.voice_default_agent_id or "(first active)",
    }


def _first_active_agent_id() -> str:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM agents WHERE active = 1 ORDER BY created_at ASC LIMIT 1"
        ).fetchone()
        return row["id"] if row else ""
