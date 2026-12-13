"""
Speech-to-text via OpenAI Whisper.
Accepts raw mulaw/pcm audio bytes; converts to WAV for upload.
"""
import io
import logging
import struct
import wave

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)


class STTError(Exception):
    pass


def pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = 8000) -> bytes:
    """
    Wrap raw PCM16 mono audio into a WAV container.
    Twilio Media Streams sends mulaw 8kHz; caller must convert to PCM16 first.
    """
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


async def transcribe(wav_bytes: bytes, language_hint: str = "") -> str:
    """
    Send WAV bytes to Whisper. Returns transcribed text.
    language_hint: 'hi' / 'en' / '' (auto).
    """
    settings = get_settings()
    if not settings.llm_api_key:
        raise STTError("LLM_API_KEY is required for Whisper.")

    url = f"{settings.llm_base_url.rstrip('/')}/audio/transcriptions"
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}

    files = {
        "file": ("audio.wav", wav_bytes, "audio/wav"),
        "model": (None, settings.whisper_model),
    }
    lang = language_hint.strip() or settings.whisper_language.strip()
    if lang:
        # Whisper accepts ISO-639-1 ('hi', 'en') — strip region
        files["language"] = (None, lang.split("-")[0])

    try:
        async with httpx.AsyncClient(timeout=45) as client:
            resp = await client.post(url, headers=headers, files=files)
    except httpx.HTTPError as exc:
        raise STTError(f"Whisper network error: {exc}") from exc

    if resp.status_code != 200:
        raise STTError(f"Whisper error {resp.status_code}: {resp.text[:200]}")

    try:
        data = resp.json()
        text = (data.get("text") or "").strip()
    except ValueError as exc:
        raise STTError(f"Malformed Whisper response: {exc}") from exc

    return text
