from __future__ import annotations

import base64
import json
import time
import uuid
from typing import Any, Dict

from fastapi import APIRouter, File, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from config import is_tts_enabled
from dependencies import conversation_repository
from logging_config import get_logger, open_session_log, close_session_log
from models.pipeline import ConversationTurn
from pipeline import process_turn, process_turn_from_text
from services.tts import synthesize_speech
from utils import decode_data_url, data_url_mime_type


router = APIRouter()
logger = get_logger(__name__)


def _maybe_synthesize(text: str | None) -> tuple[bytes | None, float | None]:
    """Return (mp3_bytes, elapsed_ms) or (None, None) when TTS is disabled/unavailable."""
    if not text or not is_tts_enabled():
        return None, None
    try:
        t_start = time.perf_counter()
        audio_bytes = synthesize_speech(text)
        elapsed_ms = (time.perf_counter() - t_start) * 1000.0
        return audio_bytes, elapsed_ms
    except Exception:
        logger.exception("TTS synthesis failed — continuing without audio")
        return None, None


def _build_payload(turn: ConversationTurn, audio_bytes: bytes | None = None) -> Dict[str, Any]:
    """Serialise a turn into the WebSocket / HTTP response envelope."""
    payload: Dict[str, Any] = {
        "turnId": turn.id,
        "transcription": turn.transcript,
        "assistant_response": turn.assistant_response,
        "latencies": turn.latencies.model_dump(),
    }
    if turn.error:
        payload["error"] = {
            "step": turn.error.step.value,
            "message": turn.error.message,
        }
    if audio_bytes:
        payload["audio"] = f"data:audio/mp3;base64,{base64.b64encode(audio_bytes).decode()}"
    return payload


@router.post("/analyze")
async def analyze(
    audio: UploadFile = File(...),
    image: UploadFile = File(...),
) -> JSONResponse:
    """Single-turn REST endpoint: accepts audio + image, returns transcript + vision answer."""
    try:
        audio_bytes = await audio.read()
        image_bytes = await image.read()

        conversation_id = str(uuid.uuid4())
        turn: ConversationTurn = await run_in_threadpool(
            process_turn,
            audio_bytes,
            audio.content_type or "audio/webm",
            image_bytes,
            conversation_id,
            conversation_repository,
        )

        tts_bytes, tts_ms = await run_in_threadpool(_maybe_synthesize, turn.assistant_response)
        if tts_ms is not None:
            turn.latencies.tts_ms = tts_ms
            # Recalculate total to include TTS
            if turn.latencies.total_ms is not None:
                turn.latencies.total_ms += tts_ms

        return JSONResponse(_build_payload(turn, tts_bytes))
    except Exception as exc:
        logger.exception("Error in /analyze handler")
        return JSONResponse(
            {"error": "internal_error", "detail": str(exc)},
            status_code=500,
        )


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """
    WebSocket endpoint for real-time conversation.

    Expects JSON messages:
      { "text": "<transcribed text>", "frame": "data:image/jpeg;base64,..." }
    or
      { "audio": "data:audio/webm;base64,...", "frame": "data:image/jpeg;base64,..." }

    Responds with JSON:
      {
        "turnId":            "<uuid>",
        "transcription":     "<user text>",
        "assistant_response":"<assistant reply>",
        "audio":             "data:audio/mp3;base64,...",   // present when TTS enabled
        "latencies":         { "transcription_ms", "vision_ms", "tts_ms", "total_ms" },
        "error":             { "step": "...", "message": "..." }  // present on failure
      }
    """
    await websocket.accept()

    # One session_id per WebSocket connection — every turn within this session
    # shares the same conversation_id so history is preserved across turns.
    session_id = str(uuid.uuid4())
    session_log_handler = open_session_log(session_id)

    logger.info(
        "Conversation session started",
        extra={"event": "ws_connect", "session_id": session_id},
    )

    try:
        while True:
            try:
                message = await websocket.receive()
            except WebSocketDisconnect:
                break
            if not isinstance(message, dict):
                continue
            if message.get("type") != "websocket.receive":
                continue

            text = message.get("text")
            if text is None:
                if message.get("bytes") is not None:
                    await websocket.send_json(
                        {"error": "invalid_payload", "detail": "binary frames not supported — send JSON text"}
                    )
                continue

            try:
                data = json.loads(text)
            except (json.JSONDecodeError, TypeError) as exc:
                logger.warning(
                    "Invalid JSON in WebSocket message",
                    extra={"event": "ws_invalid_json", "detail": str(exc)},
                )
                await websocket.send_json(
                    {"error": "invalid_payload", "detail": "payload must be valid JSON"}
                )
                continue

            if not isinstance(data, dict):
                await websocket.send_json(
                    {"error": "invalid_payload", "detail": "payload must be a JSON object"}
                )
                continue

            # ----------------------------------------------------------------
            # Payload routing:
            #   text + frame  → frontend already transcribed, vision only
            #   audio + frame → backend transcribes then vision
            # ----------------------------------------------------------------
            text_query: str = (data.get("text") or "").strip()
            audio_data_url: str = data.get("audio") or ""
            frame_data_url: str = data.get("frame") or ""

            image_bytes = decode_data_url(frame_data_url)
            if not image_bytes:
                logger.warning(
                    "Missing frame in WebSocket message",
                    extra={"event": "ws_invalid_payload"},
                )
                await websocket.send_json(
                    {"error": "invalid_payload", "detail": "frame is required"}
                )
                continue

            audio_mime_type = data_url_mime_type(audio_data_url, default="audio/webm")
            audio_bytes = decode_data_url(audio_data_url) if audio_data_url else None

            try:
                if text_query:
                    turn = await run_in_threadpool(
                        process_turn_from_text,
                        text_query,
                        image_bytes,
                        session_id,
                        conversation_repository,
                    )
                else:
                    if not audio_bytes:
                        await websocket.send_json(
                            {"error": "invalid_payload", "detail": "audio or text is required"}
                        )
                        continue

                    turn = await run_in_threadpool(
                        process_turn,
                        audio_bytes,
                        audio_mime_type,
                        image_bytes,
                        session_id,
                        conversation_repository,
                    )

                # TTS synthesis runs after the vision response is ready.
                tts_bytes, tts_ms = await run_in_threadpool(
                    _maybe_synthesize, turn.assistant_response
                )
                if tts_ms is not None:
                    turn.latencies.tts_ms = tts_ms
                    if turn.latencies.total_ms is not None:
                        turn.latencies.total_ms += tts_ms

                await websocket.send_json(_build_payload(turn, tts_bytes))

            except Exception as exc:
                logger.exception("Error processing WebSocket turn")
                try:
                    await websocket.send_json(
                        {"error": "internal_error", "detail": str(exc)},
                    )
                except Exception:
                    pass

    except WebSocketDisconnect:
        logger.info(
            "Conversation session ended by client",
            extra={"event": "ws_disconnect", "session_id": session_id},
        )
    except Exception:
        logger.exception("Unexpected WebSocket error")
        try:
            await websocket.close()
        except Exception:
            pass
    finally:
        close_session_log(session_log_handler)
