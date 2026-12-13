"""
Core call-flow: receives Twilio media chunks (mulaw), detects end-of-speech,
runs STT → agent → TTS, sends audio back.
"""
import asyncio
import base64
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import WebSocket, WebSocketDisconnect

from app.config import get_settings
from app.database import get_conn
from app.services import agent_service, chat_service, voice_session, voice_stt, voice_tts

log = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _register_call(session: voice_session.VoiceSession) -> str:
    """Insert call_logs row + sessions row + return internal session_id."""
    with get_conn() as conn:
        # Internal chat session
        chat_sid = f"call_{uuid.uuid4().hex[:16]}"
        conn.execute(
            "INSERT INTO sessions (id, agent_id, channel, external_id, created_at) "
            "VALUES (?, ?, 'voice', ?, ?)",
            (chat_sid, session.agent_id, session.call_sid, _now()),
        )
        # Call log
        conn.execute(
            "INSERT OR IGNORE INTO call_logs "
            "(call_sid, session_id, agent_id, from_number, to_number, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, 'in_progress', ?)",
            (session.call_sid, chat_sid, session.agent_id,
             session.from_number, session.to_number, _now()),
        )
    return chat_sid


def _update_call(call_sid: str, **fields) -> None:
    if not fields:
        return
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [call_sid]
    try:
        with get_conn() as conn:
            conn.execute(f"UPDATE call_logs SET {set_clause} WHERE call_sid = ?", values)
    except Exception as exc:
        log.warning("call_logs update failed: %s", exc)


def _append_transcript(call_sid: str, role: str, text: str) -> None:
    if not text.strip():
        return
    line = f"{role.upper()}: {text}"
    try:
        with get_conn() as conn:
            row = conn.execute(
                "SELECT transcript FROM call_logs WHERE call_sid = ?", (call_sid,)
            ).fetchone()
            current = (row["transcript"] if row else "") or ""
            updated = (current + "\n" + line).strip()
            conn.execute(
                "UPDATE call_logs SET transcript = ? WHERE call_sid = ?",
                (updated, call_sid),
            )
    except Exception as exc:
        log.warning("transcript append failed: %s", exc)


async def _send_audio(ws: WebSocket, stream_sid: str, mulaw_bytes: bytes) -> None:
    """
    Send audio to Twilio. Twilio requires base64-encoded mulaw chunks,
    typically 160-byte frames for 8kHz. We chunk it.
    """
    CHUNK = 160
    for i in range(0, len(mulaw_bytes), CHUNK):
        chunk = mulaw_bytes[i:i + CHUNK]
        payload = base64.b64encode(chunk).decode("ascii")
        msg = {
            "event": "media",
            "streamSid": stream_sid,
            "media": {"payload": payload},
        }
        try:
            await ws.send_text(json.dumps(msg))
        except Exception as exc:
            log.warning("send_audio failed: %s", exc)
            return
        await asyncio.sleep(0.02)


async def _speak(ws: WebSocket, session: voice_session.VoiceSession, text: str) -> None:
    """Synthesize and play. Blocks while agent is speaking."""
    session.is_agent_speaking = True
    try:
        mulaw = await voice_tts.synthesize(text)
        await _send_audio(ws, session.stream_sid, mulaw)
        # small pause so Twilio finishes playback
        await asyncio.sleep(0.3)
    except voice_tts.TTSError as exc:
        log.warning("TTS error: %s", exc)
    finally:
        session.is_agent_speaking = False


async def _process_turn(
    ws: WebSocket,
    session: voice_session.VoiceSession,
    settings,
) -> None:
    """Run one STT → agent → TTS cycle."""
    pcm16 = session.drain_audio_pcm16()
    if not pcm16:
        return

    # Skip tiny buffers (< ~0.4s of 8kHz audio)
    if len(pcm16) < 8000 * 2 * 0.4:
        return

    wav_bytes = voice_stt.pcm16_to_wav(pcm16, sample_rate=8000)

    # STT
    try:
        user_text = await voice_stt.transcribe(wav_bytes, settings.voice_language)
    except voice_stt.STTError as exc:
        log.warning("STT error: %s", exc)
        await _speak(ws, session, "क्षमा करें, मैं सुन नहीं पाया। कृपया फिर बोलिए।")
        return

    if not user_text.strip():
        return

    log.info("[%s] USER: %s", session.call_sid, user_text)
    session.transcript.append(f"USER: {user_text}")
    _append_transcript(session.call_sid, "user", user_text)

    # Agent reply (reuse existing chat pipeline)
    try:
        result = await chat_service.handle_chat(
            agent_id=session.agent_id,
            session_id=session.session_id,
            user_message=user_text,
        )
    except chat_service.ChatError as exc:
        log.error("Chat pipeline error during call: %s", exc)
        await _speak(ws, session, "क्षमा करें, तकनीकी समस्या है।")
        return

    reply = (result.get("reply") or "").strip()
    if not reply:
        reply = "ठीक है।"
    log.info("[%s] ASSISTANT: %s", session.call_sid, reply[:120])
    session.transcript.append(f"ASSISTANT: {reply}")
    _append_transcript(session.call_sid, "assistant", reply)

    session.turn_count += 1
    _update_call(session.call_sid, turn_count=session.turn_count)

    # Handle escalation → transfer to human
    if result.get("needs_human") or session.turn_count >= settings.voice_max_turns:
        session.is_human_transfer = True
        farewell = (
            "मैं आपकी बात हमारी टीम से जोड़ रहा हूँ, कृपया कुछ सेकंड रुकें।"
            if result.get("needs_human")
            else "अब मैं आपकी बात एक सीनियर से जोड़ रहा हूँ।"
        )
        await _speak(ws, session, farewell)
        await _transfer_to_human(ws, session, settings)
        return

    await _speak(ws, session, reply)


async def _transfer_to_human(ws: WebSocket, session: voice_session.VoiceSession, settings) -> None:
    """Ask Twilio to dial a human number and disconnect the AI."""
    _update_call(session.call_sid, status="transferring_human")
    session.is_closing = True

    target = settings.voice_human_transfer_number
    if not target:
        log.warning("No VOICE_HUMAN_TRANSFER_NUMBER — dropping call politely.")
        # Send Twilio a redirect to a TTS goodbye? Simpler: close stream gracefully
        try:
            await ws.close()
        except Exception:
            pass
        _update_call(session.call_sid, status="ended_no_transfer", ended_at=_now())
        return

    # Use Twilio REST to redirect current call to a <Dial>
    # TwiML will be fetched from /voice/transfer
    try:
        from urllib.parse import quote
        sid = settings.twilio_account_sid
        token = settings.twilio_auth_token
        url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls/{session.call_sid}.json"
        twiml_url = f"/voice/transfer?to={quote(target)}"
        redirect_url = settings.app_host  # unused; build absolute below

        # Build absolute URL using Twilio's webhook base — safer to redirect with TwiML directly
        # Twilio allows TwiML directly in `Twiml` param:
        twiml = f"<Response><Say>Connecting you to our team. Please hold.</Say><Dial timeout='45'>{target}</Dial></Response>"

        import httpx
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(
                url,
                data={"Twiml": twiml},
                auth=(sid, token),
            )
        if resp.status_code >= 300:
            log.warning("Twilio call redirect failed: %s %s", resp.status_code, resp.text[:200])
        else:
            log.info("[%s] Call redirected to human %s", session.call_sid, target)

    except Exception as exc:
        log.exception("Transfer failed: %s", exc)

    _update_call(session.call_sid, status="transferred", ended_at=_now())
    try:
        await ws.close()
    except Exception:
        pass


async def handle_media_stream(ws: WebSocket) -> None:
    """
    Main WebSocket handler for Twilio Media Streams.
    Twilio connects to /voice/media-stream for each call.
    """
    settings = get_settings()
    await ws.accept()

    session: voice_session.VoiceSession | None = None

    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue

            event = msg.get("event")

            if event == "start":
                start = msg.get("start", {})
                session = voice_session.VoiceSession(
                    call_sid=start.get("callSid", ""),
                    from_number=start.get("customParameters", {}).get("from", "") or "",
                    to_number=start.get("customParameters", {}).get("to", "") or "",
                    agent_id=start.get("customParameters", {}).get("agent_id", "")
                    or settings.voice_default_agent_id
                    or _first_active_agent_id() or "",
                )
                session.stream_sid = msg.get("streamSid", "")

                if not session.agent_id:
                    log.warning("No agent for incoming voice call.")
                    await ws.close()
                    return

                session.session_id = _register_call(session)
                log.info("[%s] Call started → agent=%s from=%s",
                         session.call_sid, session.agent_id, session.from_number)

                # Greeting
                greeting = (
                    "नमस्ते! आप किस सेवा के लिए कॉल कर रहे हैं? "
                    "मैं आपकी मदद करने के लिए यहाँ हूँ।"
                )
                await _speak(ws, session, greeting)

            elif event == "media" and session:
                if session.is_agent_speaking or session.is_closing:
                    continue

                payload_b64 = msg.get("media", {}).get("payload", "")
                if not payload_b64:
                    continue

                try:
                    chunk = base64.b64decode(payload_b64)
                except Exception:
                    continue

                session.append_audio(chunk)

                # Twilio sends 20ms chunks. ~50 chunks = 1 second
                # Silence tracking
                if len(chunk) >= 160:
                    # Compare against silence (mulaw silence ≈ 0xFF)
                    non_silent = sum(1 for b in chunk if b != 0xFF)
                    if non_silent > 8:
                        session.reset_silence()
                    else:
                        session.silence_ms += 20

                # End of speech trigger
                if session.silence_ms >= settings.voice_silence_ms:
                    session.reset_silence()
                    if session.buffer_bytes > 0:
                        asyncio.create_task(_process_turn(ws, session, settings))
                        # Small wait for turn processing
                        await asyncio.sleep(0.1)

                # Max utterance safety
                max_bytes = settings.voice_max_recording_sec * 8000
                if session.buffer_bytes > max_bytes:
                    session.reset_silence()
                    asyncio.create_task(_process_turn(ws, session, settings))

            elif event == "stop":
                log.info("[%s] Stream stopped", session.call_sid if session else "?")
                break

    except WebSocketDisconnect:
        log.info("Voice WebSocket disconnected")
    except Exception as exc:
        log.exception("Media stream error: %s", exc)
    finally:
        if session:
            _update_call(
                session.call_sid,
                status="ended",
                ended_at=_now(),
                duration_sec=0,
            )
        try:
            await ws.close()
        except Exception:
            pass


def _first_active_agent_id() -> str:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM agents WHERE active = 1 ORDER BY created_at ASC LIMIT 1"
        ).fetchone()
        return row["id"] if row else ""
