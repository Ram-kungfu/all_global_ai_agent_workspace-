"""
Text-to-speech via ElevenLabs.
Returns mulaw 8kHz bytes ready for Twilio Media Streams.
"""
import audioop
import logging

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)


class TTSError(Exception):
    pass


async def synthesize(text: str) -> bytes:
    """
    Generate audio for `text`. Returns mulaw 8kHz mono bytes (Twilio format).
    """
    settings = get_settings()
    if not settings.elevenlabs_api_key or not settings.elevenlabs_voice_id:
        raise TTSError("ElevenLabs not configured.")

    if not text.strip():
        raise TTSError("Empty text.")

    voice_id = settings.elevenlabs_voice_id
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"

    headers = {
        "xi-api-key": settings.elevenlabs_api_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    body = {
        "text": text[:1500],
        "model_id": settings.elevenlabs_model,
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
    }

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(url, headers=headers, json=body)
    except httpx.HTTPError as exc:
        raise TTSError(f"ElevenLabs network error: {exc}") from exc

    if resp.status_code != 200:
        raise TTSError(f"ElevenLabs error {resp.status_code}: {resp.text[:200]}")

    mp3_bytes = resp.content
    if not mp3_bytes:
        raise TTSError("Empty audio returned.")

    return _mp3_to_twilio_mulaw(mp3_bytes)


def _mp3_to_twilio_mulaw(mp3_bytes: bytes) -> bytes:
    """
    Convert MP3 → PCM16 8kHz mono → mulaw.
    Requires ffmpeg (system). If ffmpeg missing, raises TTSError.
    """
    import shutil
    import subprocess

    if not shutil.which("ffmpeg"):
        raise TTSError(
            "ffmpeg not installed. Install it: "
            "Mac: brew install ffmpeg | Linux: apt install ffmpeg | "
            "Windows: choco install ffmpeg"
        )

    try:
        result = subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error",
                "-i", "pipe:0",
                "-f", "s16le", "-acodec", "pcm_s16le",
                "-ac", "1", "-ar", "8000",
                "pipe:1",
            ],
            input=mp3_bytes,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise TTSError(f"ffmpeg timeout: {exc}") from exc

    if result.returncode != 0:
        raise TTSError(f"ffmpeg failed: {result.stderr.decode(errors='ignore')[:200]}")

    pcm16 = result.stdout
    mulaw = audioop.lin2ulaw(pcm16, 2)
    return mulaw
