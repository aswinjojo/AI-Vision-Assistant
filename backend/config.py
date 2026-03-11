from __future__ import annotations

import os
from typing import Optional


def get_api_key() -> str:
    return os.getenv("OPENAI_API_KEY") or ""


def get_org() -> Optional[str]:
    return os.getenv("OPENAI_ORG") or None


def get_transcription_model() -> str:
    return os.getenv("OPENAI_TRANSCRIPTION_MODEL", "whisper-1")


def get_vision_model() -> str:
    return os.getenv("OPENAI_VISION_MODEL", "gpt-4o-mini")


def get_tts_model() -> str:
    return os.getenv("OPENAI_TTS_MODEL", "tts-1")


def get_tts_voice() -> str:
    """OpenAI TTS voice: alloy | echo | fable | onyx | nova | shimmer."""
    return os.getenv("OPENAI_TTS_VOICE", "alloy")


def is_tts_enabled() -> bool:
    return os.getenv("TTS_ENABLED", "true").lower() in ("1", "true", "yes")
