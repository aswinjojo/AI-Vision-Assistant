from __future__ import annotations

from enum import Enum
from typing import List

from pydantic import BaseModel, Field

from models.pipeline import ConversationTurn


class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"


class Message(BaseModel):
    id: str
    role: MessageRole
    text: str


class Conversation(BaseModel):
    id: str
    turns: List[ConversationTurn] = Field(default_factory=list)
