"""Voice API route — creates LiveKit voice sessions with token generation."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.security import get_current_user
from app.database.models import User
from app.voice.session_manager import VoiceSessionInfo, create_voice_session

router = APIRouter(prefix="/api/assistant/voice", tags=["Voice AI"])


class VoiceSessionRequest(BaseModel):
    conversation_id: str | None = None


class VoiceSessionResponse(BaseModel):
    session_id: str
    room_name: str
    participant_name: str
    token: str | None
    livekit_url: str | None
    mode: str
    stt_provider: str
    tts_provider: str
    created_at: str


@router.post("/session", response_model=VoiceSessionResponse)
def create_voice_session_endpoint(
    body: VoiceSessionRequest | None = None,
    current_user: User = Depends(get_current_user),
):
    """Create a new real-time voice session.

    Returns a LiveKit JWT and room name when LiveKit is configured.
    Falls back to WebSocket mode (browser-based STT/TTS) otherwise.
    """
    conversation_id = body.conversation_id if body else None
    info: VoiceSessionInfo = create_voice_session(
        user_id=current_user.id,
        conversation_id=conversation_id,
    )
    return VoiceSessionResponse(
        session_id=info.session_id,
        room_name=info.room_name,
        participant_name=info.participant_name,
        token=info.token,
        livekit_url=info.livekit_url,
        mode=info.mode,
        stt_provider=info.stt_provider,
        tts_provider=info.tts_provider,
        created_at=info.created_at,
    )
