from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class PipelineStep(str, Enum):
    AUDIO_DECODE = "audio_decode"
    TRANSCRIPTION = "transcription"
    VISION = "vision"
    OPENAI = "openai"
    RESPONSE_DELIVERY = "response_delivery"
    UNKNOWN = "unknown"


class PipelineError(BaseModel):
    step: PipelineStep = Field(default=PipelineStep.UNKNOWN)
    message: str


class TurnLatencies(BaseModel):
    total_ms: Optional[float] = None
    transcription_ms: Optional[float] = None
    vision_ms: Optional[float] = None
    tts_ms: Optional[float] = None


class ConversationTurn(BaseModel):
    id: str
    transcript: Optional[str]
    assistant_response: Optional[str]
    latencies: TurnLatencies = Field(default_factory=TurnLatencies)
    error: Optional[PipelineError] = None
