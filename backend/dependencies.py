from database import init_db
from repositories import SqliteConversationRepository

# Initialise the SQLite schema on first import (idempotent — uses CREATE TABLE IF NOT EXISTS).
init_db()

# Single process-wide repository instance; SQLAlchemy handles per-session thread safety.
conversation_repository = SqliteConversationRepository()
