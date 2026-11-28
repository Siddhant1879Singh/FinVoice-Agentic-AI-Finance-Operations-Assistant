"""Voice session manager — LiveKit room/token lifecycle and WebSocket fallback.

Provides:
  - `create_voice_session()`: generate a LiveKit JWT for a user + room, or
    return a WebSocket-fallback session when LiveKit is not configured.
  - `VoiceSessionInfo`: structured session metadata returned to the frontend.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()


@dataclass
class VoiceSessionInfo:
    """Returned to the frontend when a voice session is created."""

    session_id: str
    room_name: str
    participant_name: str
    token: str | None  # LiveKit JWT (None when in fallback mode)
    livekit_url: str | None
    mode: str  # "livekit" | "websocket_fallback"
    stt_provider: str
    tts_provider: str
    created_at: str


def _generate_livekit_token(room_name: str, participant_name: str) -> str:
    """Generate a LiveKit JWT using the livekit-api SDK."""
    from livekit.api import AccessToken, VideoGrants  # type: ignore

    token = AccessToken(
        api_key=settings.livekit_api_key,
        api_secret=settings.livekit_api_secret,
    )
    token.with_identity(participant_name)
    token.with_name(participant_name)
    token.with_grants(
        VideoGrants(
            room_join=True,
            room=room_name,
            can_publish=True,
            can_subscribe=True,
        )
    )
    return token.to_jwt()


def create_voice_session(
    user_id: str,
    conversation_id: str | None = None,
) -> VoiceSessionInfo:
    """Create a voice session for the given user.

    If LiveKit credentials are configured, returns a LiveKit JWT.
    Otherwise, returns a WebSocket-fallback session.
    """
    session_id = str(uuid.uuid4())
    room_name = f"finvoice-{conversation_id or session_id[:8]}"
    participant_name = f"user-{user_id[:8]}"

    has_livekit = bool(
        getattr(settings, "livekit_api_key", None)
        and getattr(settings, "livekit_api_secret", None)
        and getattr(settings, "livekit_url", None)
    )

    if has_livekit:
        try:
            token = _generate_livekit_token(room_name, participant_name)
            logger.info(
                "LiveKit voice session created: room=%s, participant=%s",
                room_name,
                participant_name,
            )
            return VoiceSessionInfo(
                session_id=session_id,
                room_name=room_name,
                participant_name=participant_name,
                token=token,
                livekit_url=settings.livekit_url,
                mode="livekit",
                stt_provider=getattr(settings, "stt_provider", "openai"),
                tts_provider=getattr(settings, "tts_provider", "openai"),
                created_at=datetime.now(timezone.utc).isoformat(),
            )
        except Exception as exc:
            logger.warning("LiveKit token generation failed: %s — falling back to WebSocket", exc)

    # WebSocket fallback: browser handles STT via Web Speech API, server handles
    # agent processing, browser handles TTS via Web Speech API or server-streamed audio.
    logger.info("Voice session in WebSocket fallback mode: session=%s", session_id)
    return VoiceSessionInfo(
        session_id=session_id,
        room_name=room_name,
        participant_name=participant_name,
        token=None,
        livekit_url=None,
        mode="websocket_fallback",
        stt_provider="browser",
        tts_provider="browser",
        created_at=datetime.now(timezone.utc).isoformat(),
    )
