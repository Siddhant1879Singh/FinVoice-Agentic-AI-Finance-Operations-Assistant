"""Voice Activity Detection and interruption handling logic.

Provides a lightweight VAD state machine on top of LiveKit's audio events.
When configured without LiveKit, falls back to energy-based heuristics.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum

from app.core.logging import get_logger

logger = get_logger(__name__)


class VADState(str, Enum):
    SILENCE = "silence"
    SPEECH_START = "speech_start"
    SPEAKING = "speaking"
    SPEECH_END = "speech_end"


@dataclass
class VADConfig:
    """Tunable VAD parameters."""

    # Minimum consecutive speaking frames to trigger SPEECH_START
    speech_onset_frames: int = 3
    # Minimum consecutive silence frames to trigger SPEECH_END
    silence_offset_frames: int = 15
    # Energy threshold (RMS 0–1 normalized) below which a frame is "silent"
    energy_threshold: float = 0.015
    # Whether bot audio playback should be interrupted on user speech
    allow_interruption: bool = True
    # Minimum seconds of bot speech before interruption is allowed
    interruption_grace_period_s: float = 0.8


@dataclass
class VADHandler:
    """Lightweight state machine for voice activity detection.

    Usage:
        handler = VADHandler()
        for frame in audio_frames:
            event = handler.process_frame(frame_rms_energy)
            if event == VADState.SPEECH_START:
                # user started speaking — pause bot TTS
            elif event == VADState.SPEECH_END:
                # user finished — send buffered audio to STT
    """

    config: VADConfig = field(default_factory=VADConfig)
    _state: VADState = field(default=VADState.SILENCE, init=False)
    _speech_frame_count: int = field(default=0, init=False)
    _silence_frame_count: int = field(default=0, init=False)
    _bot_playback_started_at: float | None = field(default=None, init=False)
    _interrupted: bool = field(default=False, init=False)

    def process_frame(self, rms_energy: float) -> VADState | None:
        """Process one audio frame's RMS energy value.

        Returns a state transition event or None if state did not change.
        """
        is_speech = rms_energy > self.config.energy_threshold

        if self._state == VADState.SILENCE:
            if is_speech:
                self._speech_frame_count += 1
                self._silence_frame_count = 0
                if self._speech_frame_count >= self.config.speech_onset_frames:
                    self._state = VADState.SPEECH_START
                    self._speech_frame_count = 0
                    logger.debug("VAD: SPEECH_START (energy=%.4f)", rms_energy)
                    return VADState.SPEECH_START
            else:
                self._speech_frame_count = 0

        elif self._state in (VADState.SPEECH_START, VADState.SPEAKING):
            self._state = VADState.SPEAKING
            if not is_speech:
                self._silence_frame_count += 1
                if self._silence_frame_count >= self.config.silence_offset_frames:
                    self._state = VADState.SPEECH_END
                    self._silence_frame_count = 0
                    logger.debug("VAD: SPEECH_END")
                    return VADState.SPEECH_END
            else:
                self._silence_frame_count = 0

        elif self._state == VADState.SPEECH_END:
            self._state = VADState.SILENCE
            if is_speech:
                # Immediately re-trigger
                self._speech_frame_count = 1

        return None

    def notify_bot_playback_started(self) -> None:
        """Call when the bot begins speaking so interruption grace period starts."""
        self._bot_playback_started_at = time.monotonic()
        self._interrupted = False
        logger.debug("VAD: bot playback started")

    def notify_bot_playback_stopped(self) -> None:
        """Call when the bot finishes speaking."""
        self._bot_playback_started_at = None
        logger.debug("VAD: bot playback stopped")

    def should_interrupt_bot(self, rms_energy: float) -> bool:
        """Return True if user speech should interrupt the bot's response."""
        if not self.config.allow_interruption:
            return False
        if self._bot_playback_started_at is None:
            return False
        if self._interrupted:
            return False
        elapsed = time.monotonic() - self._bot_playback_started_at
        if elapsed < self.config.interruption_grace_period_s:
            return False
        is_clear_speech = rms_energy > self.config.energy_threshold * 2
        if is_clear_speech:
            self._interrupted = True
            logger.info("VAD: interruption detected (energy=%.4f, elapsed=%.2fs)", rms_energy, elapsed)
            return True
        return False

    def reset(self) -> None:
        """Reset state between turns."""
        self._state = VADState.SILENCE
        self._speech_frame_count = 0
        self._silence_frame_count = 0
        self._bot_playback_started_at = None
        self._interrupted = False
