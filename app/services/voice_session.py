"""
Per-call state container. Tracks audio buffer, turn count, agent, session.
"""
import audioop
import logging
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Optional

log = logging.getLogger(__name__)


def mulaw_to_pcm16(mulaw_bytes: bytes) -> bytes:
    return audioop.ulaw2lin(mulaw_bytes, 2)


@dataclass
class VoiceSession:
    call_sid: str
    from_number: str
    to_number: str
    agent_id: str
    session_id: str = ""
    stream_sid: str = ""

    # Audio buffer (mulaw chunks from Twilio)
    buffer: Deque[bytes] = field(default_factory=deque)
    buffer_bytes: int = 0
    speaking_started: bool = False
    silence_ms: int = 0

    turn_count: int = 0
    transcript: list[str] = field(default_factory=list)
    is_closing: bool = False
    is_human_transfer: bool = False

    # Playback — so we don't talk over customer
    is_agent_speaking: bool = False

    def append_audio(self, mulaw_chunk: bytes) -> None:
        self.buffer.append(mulaw_chunk)
        self.buffer_bytes += len(mulaw_chunk)

    def drain_audio(self) -> bytes:
        """Return all buffered audio and reset."""
        joined = b"".join(self.buffer)
        self.buffer.clear()
        self.buffer_bytes = 0
        return joined

    def drain_audio_pcm16(self) -> bytes:
        return mulaw_to_pcm16(self.drain_audio())

    def reset_silence(self) -> None:
        self.silence_ms = 0
