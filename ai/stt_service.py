"""Whisper speech-to-text service for Tamil, English, and mixed Tamil-English audio."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")


@dataclass
class VoiceTranscriptResult:
    """Result of transcribing a citizen voice complaint."""

    transcript: str
    detected_language: str
    backend: str


class VoiceTranscriptionService:
    """Uses faster-whisper for Tamil and English audio file transcription."""

    def __init__(self, model_size: Optional[str] = None) -> None:
        self._model_size = model_size or os.getenv("CIVICLENS_WHISPER_MODEL", "tiny")
        self._model = None

    def _get_model(self):
        if self._model is None:
            from faster_whisper import WhisperModel

            self._model = WhisperModel(self._model_size, device="cpu", compute_type="int8")
        return self._model

    def transcribe_file(self, audio_path: Path, language_hint: Optional[str] = None) -> VoiceTranscriptResult:
        if not audio_path.is_file():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        try:
            model = self._get_model()
        except ImportError as exc:
            raise RuntimeError(
                "Whisper speech-to-text requires 'faster-whisper'. Install it or enter text directly."
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Could not load Whisper model '{self._model_size}': {exc}") from exc

        try:
            lang_arg = language_hint if language_hint in ("ta", "en") else None
            segments, info = model.transcribe(str(audio_path), language=lang_arg, beam_size=1)
            text = " ".join(seg.text.strip() for seg in segments).strip()
            if not text:
                raise ValueError("No intelligible speech detected in audio file.")
            detected = getattr(info, "language", None) or (language_hint or "unknown")
            return VoiceTranscriptResult(
                transcript=text,
                detected_language=str(detected),
                backend=f"faster-whisper-{self._model_size}",
            )
        except Exception as exc:
            raise RuntimeError(f"Audio transcription failed: {exc}") from exc
