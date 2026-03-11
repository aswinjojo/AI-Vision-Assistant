from __future__ import annotations

import base64
import time
from typing import TYPE_CHECKING, List, Optional

from openai import APITimeoutError, APIError
from openai.types.chat import ChatCompletionMessageParam

from config import get_vision_model
from logging_config import get_logger
from services.client import get_client

if TYPE_CHECKING:
    from models.pipeline import ConversationTurn

logger = get_logger(__name__)

# Maximum number of prior turns injected as context. Keeps the prompt bounded.
_MAX_HISTORY_TURNS = 6


def vision_answer(
    image_bytes: bytes,
    question: str,
    history: Optional[List["ConversationTurn"]] = None,
) -> str:
    """Ask a vision-capable OpenAI model about an image.

    *history* is an ordered list of prior ``ConversationTurn`` objects for the
    same session. Up to ``_MAX_HISTORY_TURNS`` recent turns are prepended as
    plain text messages so the model retains conversational context. The
    *current* turn always ends with the JPEG image.
    """
    vision_model = get_vision_model()
    client = get_client()

    messages: List[ChatCompletionMessageParam] = [
        {
            "role": "system",
            "content": (
                "You are a helpful visual assistant with a persistent memory of the ongoing conversation. "
                "Use the full conversation history to maintain continuity across turns — if the user references "
                "something from an earlier exchange (e.g. 'that thing', 'what I showed you before', 'like you said'), "
                "connect it to what was discussed previously. "
                "Answer clearly and directly based on what you can see in the current image and the user's question, "
                "incorporating any relevant prior context naturally."
            ),
        }
    ]

    # Inject prior turns as plain-text context (no images to avoid token bloat)
    if history:
        for turn in history[-_MAX_HISTORY_TURNS:]:
            if turn.transcript:
                messages.append({"role": "user", "content": turn.transcript})
            if turn.assistant_response:
                messages.append({"role": "assistant", "content": turn.assistant_response})

    b64 = base64.b64encode(image_bytes).decode("ascii")
    image_url = f"data:image/jpeg;base64,{b64}"

    messages.append(
        {
            "role": "user",
            "content": [
                {"type": "text", "text": question or "Describe what you see in this image."},
                {"type": "image_url", "image_url": {"url": image_url}},
            ],
        }
    )

    logger.info(
        "Vision call started",
        extra={"event": "vision_start", "history_turns": len(history) if history else 0},
    )
    start = time.perf_counter()
    try:
        response = client.chat.completions.create(model=vision_model, messages=messages)

        text = ""
        if response.choices and response.choices[0].message.content:
            text = response.choices[0].message.content

        latency_ms = (time.perf_counter() - start) * 1000.0
        logger.info(
            "Vision call finished",
            extra={"event": "vision_complete", "latency_ms": latency_ms},
        )
        return text or "I could not generate a description for this image."
    except (APITimeoutError, APIError) as exc:
        latency_ms = (time.perf_counter() - start) * 1000.0
        logger.exception(
            "OpenAI vision error",
            extra={"event": "vision_error", "latency_ms": latency_ms},
        )
        raise RuntimeError(f"vision_failed: {exc}") from exc
