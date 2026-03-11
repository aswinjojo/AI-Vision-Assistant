from __future__ import annotations

from abc import ABC, abstractmethod
from threading import Lock
from typing import Dict, List

from database import TurnRecord, get_db_session
from models import Conversation, ConversationTurn
from models.pipeline import PipelineError, PipelineStep, TurnLatencies


class ConversationRepository(ABC):
    @abstractmethod
    def append_turn(self, conversation_id: str, turn: ConversationTurn) -> None:
        raise NotImplementedError

    @abstractmethod
    def list_turns(self, conversation_id: str) -> List[ConversationTurn]:
        raise NotImplementedError


# ---------------------------------------------------------------------------
# In-memory implementation (kept for tests / local dev without SQLite)
# ---------------------------------------------------------------------------

class InMemoryConversationRepository(ConversationRepository):
    def __init__(self) -> None:
        self._conversations: Dict[str, Conversation] = {}
        self._lock = Lock()

    def append_turn(self, conversation_id: str, turn: ConversationTurn) -> None:
        with self._lock:
            convo = self._conversations.get(conversation_id)
            if convo is None:
                convo = Conversation(id=conversation_id)
                self._conversations[conversation_id] = convo
            convo.turns.append(turn)

    def list_turns(self, conversation_id: str) -> List[ConversationTurn]:
        with self._lock:
            convo = self._conversations.get(conversation_id)
            if convo is None:
                return []
            return list(convo.turns)


# ---------------------------------------------------------------------------
# SQLite-backed implementation (Tier 2 default)
# ---------------------------------------------------------------------------

def _record_to_turn(record: TurnRecord) -> ConversationTurn:
    error = None
    if record.error_message:
        try:
            step = PipelineStep(record.error_step)
        except (ValueError, TypeError):
            step = PipelineStep.UNKNOWN
        error = PipelineError(step=step, message=record.error_message)

    return ConversationTurn(
        id=record.id,
        transcript=record.transcript,
        assistant_response=record.assistant_response,
        latencies=TurnLatencies(
            transcription_ms=record.transcription_ms,
            vision_ms=record.vision_ms,
            tts_ms=record.tts_ms,
            total_ms=record.total_ms,
        ),
        error=error,
    )


class SqliteConversationRepository(ConversationRepository):
    """Thread-safe SQLite repository using SQLAlchemy ORM."""

    def append_turn(self, conversation_id: str, turn: ConversationTurn) -> None:
        record = TurnRecord(
            id=turn.id,
            conversation_id=conversation_id,
            transcript=turn.transcript,
            assistant_response=turn.assistant_response,
            transcription_ms=turn.latencies.transcription_ms,
            vision_ms=turn.latencies.vision_ms,
            tts_ms=turn.latencies.tts_ms,
            total_ms=turn.latencies.total_ms,
            error_step=turn.error.step.value if turn.error else None,
            error_message=turn.error.message if turn.error else None,
        )
        with get_db_session() as session:
            session.add(record)

    def list_turns(self, conversation_id: str) -> List[ConversationTurn]:
        with get_db_session() as session:
            records = (
                session.query(TurnRecord)
                .filter(TurnRecord.conversation_id == conversation_id)
                .order_by(TurnRecord.created_at)
                .all()
            )
            return [_record_to_turn(r) for r in records]

