"""Text-to-Speech provider abstraction with OpenAI TTS adapter."""

from __future__ import annotations

import abc

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()


class TTSProvider(abc.ABC):
    """Abstract Text-to-Speech interface."""

    @abc.abstractmethod
    def synthesize(self, text: str) -> bytes:
        """Synthesize speech from text. Returns raw audio bytes (MP3)."""

    @property
    @abc.abstractmethod
    def provider_name(self) -> str: ...


class OpenAITTSProvider(TTSProvider):
    """OpenAI TTS API adapter (tts-1 / tts-1-hd)."""

    @property
    def provider_name(self) -> str:
        return "openai_tts"

    def synthesize(self, text: str) -> bytes:
        try:
            from openai import OpenAI  # type: ignore

            client = OpenAI(api_key=settings.openai_api_key)
            tts_voice = getattr(settings, "tts_voice", "alloy")
            response = client.audio.speech.create(
                model=settings.tts_model,
                voice=tts_voice,
                input=text,
                response_format="mp3",
            )
            return response.content
        except Exception as exc:
            logger.warning("OpenAI TTS failed: %s — returning empty bytes", exc)
            return b""


class BrowserFallbackTTSProvider(TTSProvider):
    """Stub provider — signals frontend to use Web Speech API synthesis."""

    @property
    def provider_name(self) -> str:
        return "browser_fallback"

    def synthesize(self, text: str) -> bytes:
        logger.info(
            "BrowserFallbackTTSProvider called — synthesis should happen in browser. text=%r",
            text[:80],
        )
        return b""


def get_tts_provider() -> TTSProvider:
    """Factory: return configured TTS provider, falling back to browser stub."""
    provider_name = getattr(settings, "tts_provider", "openai").lower()
    if provider_name == "openai" and settings.openai_api_key:
        logger.info("TTS provider: OpenAI TTS (%s)", settings.tts_model)
        return OpenAITTSProvider()
    logger.info("TTS provider: BrowserFallback (no API key configured)")
    return BrowserFallbackTTSProvider()
