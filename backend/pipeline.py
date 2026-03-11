from __future__ import annotations

import time
import uuid

from logging_config import get_logger
from models.pipeline import ConversationTurn, PipelineError, PipelineStep, TurnLatencies
from repositories import ConversationRepository
from services.transcription import transcribe_audio
from services.vision import vision_answer


logger = get_logger(__name__)

# Minimum audio size (bytes) to send to Whisper; smaller chunks often get "corrupted or unsupported"
MIN_AUDIO_BYTES_FOR_TRANSCRIPTION = 10_000


def process_turn(
    audio_bytes: bytes,
    audio_mime: str,
    image_bytes: bytes,
    conversation_id: str,
    repository: ConversationRepository | None = None,
) -> ConversationTurn:
    """
    Process a single conversational turn:
      - Transcribe audio.
      - Ask vision model about the current frame with the transcript as question.
    """
    correlation_id = str(uuid.uuid4())

    logger.info(
        "Pipeline start",
        extra={
            "event": "pipeline_start",
            "correlation_id": correlation_id,
            "conversation_id": conversation_id,
            "audio_size": len(audio_bytes),
            "image_size": len(image_bytes),
        },
    )

    latencies = TurnLatencies()
    transcript = None
    answer = None
    error: PipelineError | None = None

    total_start = time.perf_counter()

    # Transcription step (skip if audio too small to avoid Whisper 400)
    if len(audio_bytes) >= MIN_AUDIO_BYTES_FOR_TRANSCRIPTION:
        try:
            t_start = time.perf_counter()
            transcript = transcribe_audio(audio_bytes, mime_type=audio_mime)
            latencies.transcription_ms = (time.perf_counter() - t_start) * 1000.0
        except Exception as exc:
            error = PipelineError(step=PipelineStep.TRANSCRIPTION, message=str(exc))
            logger.exception(
                "Transcription failed",
                extra={
                    "event": "pipeline_error",
                    "correlation_id": correlation_id,
                    "step": error.step.value,
                },
            )
    else:
        logger.info(
            "Skipping transcription (audio too short)",
            extra={
                "event": "pipeline_skip_transcription",
                "correlation_id": correlation_id,
                "audio_size": len(audio_bytes),
            },
        )

    # Vision step: always run (use transcript or default prompt)
    # Fetch prior turns from this session to provide conversational memory.
    prior_turns = repository.list_turns(conversation_id) if repository else []
    try:
        v_start = time.perf_counter()
        question = transcript if transcript else "Describe what you see in this image."
        answer = vision_answer(image_bytes, question=question, history=prior_turns)
        latencies.vision_ms = (time.perf_counter() - v_start) * 1000.0
    except Exception as exc:
        if error is None:
            error = PipelineError(step=PipelineStep.VISION, message=str(exc))
        logger.exception(
            "Vision call failed",
            extra={"event": "pipeline_error", "correlation_id": correlation_id, "step": "vision"},
        )

    latencies.total_ms = (time.perf_counter() - total_start) * 1000.0

    turn = ConversationTurn(
        id=correlation_id,
        transcript=transcript,
        assistant_response=answer,
        latencies=latencies,
        error=error,
    )

    if repository is not None:
        repository.append_turn(conversation_id, turn)

    logger.info(
        "Pipeline finished",
        extra={
            "event": "conversation_step",
            "correlation_id": correlation_id,
            "conversation_id": conversation_id,
            "status": "error" if error else "success",
            "total_latency_ms": latencies.total_ms,
        },
    )

    return turn


def process_turn_from_text(
    text_query: str,
    image_bytes: bytes,
    conversation_id: str,
    repository: ConversationRepository | None = None,
) -> ConversationTurn:
    """Process a turn where transcription was already performed client-side.

    Skips the audio-transcription step, fetches conversation history for memory,
    calls the vision model, and persists the resulting turn.
    """
    correlation_id = str(uuid.uuid4())

    logger.info(
        "Pipeline start (text path)",
        extra={
            "event": "pipeline_start_text",
            "correlation_id": correlation_id,
            "conversation_id": conversation_id,
        },
    )

    prior_turns = repository.list_turns(conversation_id) if repository else []

    v_start = time.perf_counter()
    answer: str | None = None
    error: PipelineError | None = None
    latencies = TurnLatencies()

    total_start = v_start
    try:
        answer = vision_answer(image_bytes, question=text_query, history=prior_turns)
        latencies.vision_ms = (time.perf_counter() - v_start) * 1000.0
    except Exception as exc:
        error = PipelineError(step=PipelineStep.VISION, message=str(exc))
        logger.exception(
            "Vision call failed (text path)",
            extra={"event": "pipeline_error", "correlation_id": correlation_id, "step": "vision"},
        )

    latencies.total_ms = (time.perf_counter() - total_start) * 1000.0

    turn = ConversationTurn(
        id=correlation_id,
        transcript=text_query,
        assistant_response=answer,
        latencies=latencies,
        error=error,
    )

    if repository is not None:
        repository.append_turn(conversation_id, turn)

    logger.info(
        "Pipeline finished (text path)",
        extra={
            "event": "conversation_step",
            "correlation_id": correlation_id,
            "conversation_id": conversation_id,
            "status": "error" if error else "success",
            "total_latency_ms": latencies.total_ms,
        },
    )

    return turn
