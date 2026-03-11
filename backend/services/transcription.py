from __future__ import annotations

import io
import time

from openai import APITimeoutError, APIError

from config import get_transcription_model
from logging_config import get_logger
from services.client import get_client


logger = get_logger(__name__)


def transcribe_audio(audio_bytes: bytes, mime_type: str = "audio/webm") -> str:
    """Transcribe audio bytes to text using OpenAI's speech-to-text API."""
    speech_model = get_transcription_model()
    logger.info(
        "Transcription started",
        extra={"event": "transcription_start", "mime_type": mime_type},
    )
    client = get_client()

    start = time.perf_counter()
    try:
        file_obj = io.BytesIO(audio_bytes)
        file_obj.name = f"audio.{_guess_extension(mime_type)}"

        response = client.audio.transcriptions.create(
            model=speech_model,
            file=file_obj,
        )
        text = getattr(response, "text", "") or ""
        latency_ms = (time.perf_counter() - start) * 1000.0
        logger.info(
            "Transcription finished",
            extra={
                "event": "transcription_complete",
                "latency_ms": latency_ms,
                "text_preview": text[:80],
            },
        )
        return text
    except (APITimeoutError, APIError) as exc:
        latency_ms = (time.perf_counter() - start) * 1000.0
        logger.exception(
            "OpenAI transcription error",
            extra={"event": "transcription_error", "latency_ms": latency_ms},
        )
        raise RuntimeError(f"transcription_failed: {exc}") from exc


def _guess_extension(mime_type: str) -> str:
    if "wav" in mime_type:
        return "wav"
    if "ogg" in mime_type:
        return "ogg"
    if "mp3" in mime_type:
        return "mp3"
    if "m4a" in mime_type or "mp4" in mime_type:
        return "m4a"
    return "webm"
