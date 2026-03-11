from __future__ import annotations

import datetime
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

from sqlalchemy import Column, DateTime, Float, String, Text, create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker


_DB_PATH = Path(__file__).resolve().parent / "conversations.db"

engine = create_engine(
    f"sqlite:///{_DB_PATH}",
    connect_args={"check_same_thread": False},
)

SessionFactory = sessionmaker(bind=engine)

Base = declarative_base()


class TurnRecord(Base):
    """Persisted representation of a single conversational turn."""

    __tablename__ = "turns"

    id = Column(String, primary_key=True)
    conversation_id = Column(String, nullable=False, index=True)
    transcript = Column(Text, nullable=True)
    assistant_response = Column(Text, nullable=True)

    # Per-step latencies (milliseconds)
    transcription_ms = Column(Float, nullable=True)
    vision_ms = Column(Float, nullable=True)
    tts_ms = Column(Float, nullable=True)
    total_ms = Column(Float, nullable=True)

    # Error information (null when turn succeeded)
    error_step = Column(String, nullable=True)
    error_message = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)


@contextmanager
def get_db_session() -> Generator[Session, None, None]:
    """Context-managed DB session: commits on success, rolls back on exception."""
    session = SessionFactory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db() -> None:
    """Create all tables if they don't already exist."""
    Base.metadata.create_all(engine)
