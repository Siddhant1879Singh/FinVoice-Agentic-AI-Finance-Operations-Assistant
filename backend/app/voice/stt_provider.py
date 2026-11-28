"""Speech-to-Text provider abstraction with OpenAI Whisper adapter."""

from __future__ import annotations

import abc
import io
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()


class STTProvider(abc.ABC):
    """Abstract Speech-to-Text interface."""

    @abc.abstractmethod
    def transcribe(self, audio_bytes: bytes, mime_type: str = "audio/wav") -> str:
        """Transcribe audio bytes to text. Returns the transcription string."""

    @property
    @abc.abstractmethod
    def provider_name(self) -> str: ...


class WhisperSTTProvider(STTProvider):
    """OpenAI Whisper API adapter."""

    @property
    def provider_name(self) -> str:
        return "openai_whisper"

    def transcribe(self, audio_bytes: bytes, mime_type: str = "audio/wav") -> str:
        try:
            from openai import OpenAI  # type: ignore

            client = OpenAI(api_key=settings.openai_api_key)
            # Determine file extension from mime type
            ext_map = {
                "audio/wav": "wav",
                "audio/webm": "webm",
                "audio/mp4": "mp4",
                "audio/mpeg": "mp3",
                "audio/ogg": "ogg",
            }
            ext = ext_map.get(mime_type, "wav")
            audio_file = io.BytesIO(audio_bytes)
            audio_file.name = f"audio.{ext}"
            result = client.audio.transcriptions.create(
                model=settings.stt_model,
                file=audio_file,
                response_format="text",
            )
            return str(result).strip()
        except Exception as exc:
            logger.warning("Whisper STT failed: %s — returning empty string", exc)
            return ""


class BrowserFallbackSTTProvider(STTProvider):
    """Stub provider used when no STT API key is configured.

    Real transcription is performed in the browser via the Web Speech API
    and sent as text; this server-side stub only logs the event.
    """

    @property
    def provider_name(self) -> str:
        return "browser_fallback"

    def transcribe(self, audio_bytes: bytes, mime_type: str = "audio/wav") -> str:
        logger.info(
            "BrowserFallbackSTTProvider called — transcription should come from browser. "
            "audio_bytes length=%d",
            len(audio_bytes),
        )
        return "[Browser transcription expected — no server-side STT configured]"


def get_stt_provider() -> STTProvider:
    """Factory: return configured STT provider, falling back to browser stub."""
    provider_name = getattr(settings, "stt_provider", "openai").lower()
    if provider_name == "openai" and settings.openai_api_key:
        logger.info("STT provider: OpenAI Whisper (%s)", settings.stt_model)
        return WhisperSTTProvider()
    logger.info("STT provider: BrowserFallback (no API key configured)")
    return BrowserFallbackSTTProvider()
