from __future__ import annotations

from openai import OpenAI

from config import get_api_key, get_org, get_tts_model, get_tts_voice


def _get_client() -> OpenAI:
    return OpenAI(api_key=get_api_key(), organization=get_org())


def synthesize_speech(text: str) -> bytes:
    """Convert *text* to MP3 audio bytes via the OpenAI TTS API.

    Returns raw MP3 bytes suitable for streaming or base-64 encoding.
    Raises ``openai.OpenAIError`` on API failure.
    """
    client = _get_client()
    response = client.audio.speech.create(
        model=get_tts_model(),
        voice=get_tts_voice(),  # type: ignore[arg-type]
        input=text,
        response_format="mp3",
    )
    # The SDK returns a streaming response; .read() materialises the full body.
    return response.read()
