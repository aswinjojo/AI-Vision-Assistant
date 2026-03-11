from __future__ import annotations

from typing import Optional, Tuple

from openai import OpenAI

from config import get_api_key, get_org
from logging_config import get_logger


logger = get_logger(__name__)

_cached_client: Optional[OpenAI] = None


def get_client() -> OpenAI:
    """Return the shared OpenAI client, creating it on first call."""
    global _cached_client
    if _cached_client is None:
        api_key = get_api_key()
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not set. Add it to backend/.env")
        _cached_client = OpenAI(api_key=api_key, organization=get_org())
    return _cached_client


def _probe() -> Tuple[bool, Optional[str]]:
    """
    Shared probe: verify the API key is set and the client can be constructed.
    Avoids a live network call on every health-check — successful conversation
    turns already prove end-to-end reachability.
    """
    try:
        api_key = get_api_key()
        if not api_key:
            return False, "API key not configured"
        get_client()
        return True, f"configured (model: {_transcription_model_name()})"
    except Exception as exc:
        logger.exception("OpenAI client probe failed", extra={"event": "openai_health_error"})
        return False, f"error: {exc}"


def _transcription_model_name() -> str:
    from config import get_transcription_model  # local import avoids circular at module level
    return get_transcription_model()


def health_check_transcription() -> Tuple[bool, Optional[str]]:
    """Health probe for the transcription (Whisper) pipeline component."""
    ok, detail = _probe()
    if ok:
        from config import get_transcription_model
        return True, f"configured (model: {get_transcription_model()})"
    return ok, detail


def health_check_vision() -> Tuple[bool, Optional[str]]:
    """Health probe for the vision (GPT-4o) pipeline component."""
    ok, detail = _probe()
    if ok:
        from config import get_vision_model
        return True, f"configured (model: {get_vision_model()})"
    return ok, detail
