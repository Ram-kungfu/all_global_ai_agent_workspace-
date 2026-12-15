"""
Voice Call + IVR Routing (multi-agent call center).
- /voice/incoming   → IVR menu ("Press 1 for Clinic, 2 for Pizza...")
- /voice/select     → routes call to selected agent
- /voice/media-stream → actual AI conversation
"""
import logging
from typing import Any, Dict, List
from urllib.parse import quote

from fastapi import APIRouter, Query, Request, WebSocket
from fastapi.responses import JSONResponse, Response

from app.config import get_settings
from app.database import get_conn
from app.services import voice_stream_handler

log = logging.getLogger(__name__)
router = APIRouter(prefix="/voice", tags=["voice"])


def _agents_with_ivr() -> List[Dict[str, Any]]:
    """Return active agents that have IVR digit assigned."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, name, ivr_digit FROM agents "
            "WHERE active = 1 AND ivr_digit != '' ORDER BY ivr_digit"
        ).fetchall()
    return [dict(r) for r in rows]


def _first_active_agent() -> str:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM agents WHERE active = 1 ORDER BY created_at ASC LIMIT 1"
        ).fetchone()
    return row["id"] if row else ""
    
@router.post("/incoming")
async def voice_incoming(request: Request) -> Response:
    """
    Twilio Voice webhook. Resolves the agent based on the To number
    (Bring Your Own Number) first, then IVR digits, then default agent.
    """
    settings = get_settings()
    form = await request.form()
    from_number = str(form.get("From", ""))
    to_number = str(form.get("To", ""))
    call_sid = str(form.get("CallSid", ""))

    log.info("Incoming voice call: sid=%s from=%s to=%s", call_sid, from_number, to_number)

    if not settings.voice_ready():
        twiml = (
            "<?xml version='1.0' encoding='UTF-8'?>"
            "<Response><Say language='hi-IN'>"
            "क्षमा करें, फ़ोन सेवा अभी उपलब्ध नहीं है।"
            "</Say><Hangup/></Response>"
        )
        return Response(content=twiml, media_type="application/xml")

    # 1) NEW: Try phone-number → agent mapping (Bring Your Own Number)
    try:
        from app.routers.phone_numbers import lookup_agent_by_phone
        mapped_agent = lookup_agent_by_phone(to_number)
    except Exception as exc:
        log.warning("Phone number lookup failed: %s", exc)
        mapped_agent = None

    if mapped_agent:
        log.info("Routing call to agent '%s' (matched To=%s)", mapped_agent, to_number)
        return await _direct_connect(request, to_number, from_number, agent_id=mapped_agent)

    # 2) Else — IVR menu (if any agents have digits)
    agents = _agents_with_ivr()
    if not agents:
        return await _direct_connect(request, to_number, from_number)

    parts = ["<Say language='hi-IN'>Welcome. Please choose from the following options.</Say>"]
    for a in agents:
        parts.append(
            f"<Say language='hi-IN'>For {a['name']}, press {a['ivr_digit']}.</Say>"
        )
    parts.append(
        f"<Gather numDigits='1' timeout='8' "
        f"action='/voice/select?to={quote(to_number)}' method='POST'>"
        f"<Say language='hi-IN'>Please press a number now.</Say>"
        f"</Gather>"
    )
    parts.append(
        "<Say language='hi-IN'>No input received. Goodbye.</Say><Hangup/>"
    )

    twiml = "<?xml version='1.0' encoding='UTF-8'?><Response>" + "".join(parts) + "</Response>"
    return Response(content=twiml, media_type="application/xml")



    # No IVR agents configured → direct connect to first active
    


@router.post("/select")
async def voice_select(request: Request, to: str = Query(default="")) -> Response:
    """
    Called after Gather — reads Digits and routes to matching agent.
    """
    form = await request.form()
    digit = str(form.get("Digits", "")).strip()

    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, name FROM agents WHERE active = 1 AND ivr_digit = ? LIMIT 1",
            (digit,),
        ).fetchone()

    if not row:
        twiml = (
            "<?xml version='1.0' encoding='UTF-8'?>"
            "<Response><Say language='hi-IN'>Invalid option. Goodbye.</Say><Hangup/></Response>"
        )
        return Response(content=twiml, media_type="application/xml")

    return await _direct_connect(request, to, "", agent_id=row["id"])


async def _direct_connect(
    request: Request,
    to_number: str,
    from_number: str = "",
    agent_id: str = "",
) -> Response:
    """Connect the call to a specific agent via media stream."""
    settings = get_settings()
    if not agent_id:
        agent_id = settings.voice_default_agent_id or _first_active_agent()

    scheme = "wss" if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https" else "ws"
    host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    stream_url = f"{scheme}://{host}/voice/media-stream"

    twiml = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<Response>"
        "<Say language='hi-IN'>Please wait while we connect you.</Say>"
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


@router.get("/ivr-map")
def ivr_map() -> List[Dict[str, Any]]:
    """Debug: show which agent maps to which IVR digit."""
    return _agents_with_ivr()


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
        "ivr_agents": len(_agents_with_ivr()),
}
