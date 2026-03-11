import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict


_LOGS_DIR = Path(__file__).resolve().parent / "logs"


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        log_record: Dict[str, Any] = {
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
            "time": self.formatTime(record, self.datefmt),
        }

        # Include extra fields if present
        for key, value in record.__dict__.items():
            if key.startswith("_"):
                continue
            if key in log_record:
                continue
            # Skip standard LogRecord attributes
            if key in (
                "name",
                "msg",
                "args",
                "levelname",
                "levelno",
                "pathname",
                "filename",
                "module",
                "exc_info",
                "exc_text",
                "stack_info",
                "lineno",
                "funcName",
                "created",
                "msecs",
                "relativeCreated",
                "thread",
                "threadName",
                "processName",
                "process",
            ):
                continue
            log_record[key] = value

        return json.dumps(log_record, ensure_ascii=False)


class _SessionStamper(logging.Filter):
    """Injects `session_id` into every log record passing through a handler."""

    def __init__(self, session_id: str) -> None:
        super().__init__()
        self.session_id = session_id

    def filter(self, record: logging.LogRecord) -> bool:
        record.session_id = self.session_id
        return True


def configure_logging(level: int = logging.INFO) -> None:
    """Set up stdout JSON logging for the process (uvicorn / startup messages)."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    root.addHandler(handler)


def open_session_log(session_id: str) -> logging.FileHandler:
    """
    Create a per-session JSON log file and attach it to the root logger.

    The file is placed in logs/ and named:
        session_<YYYYMMDD>_<HHMMSS>_<first-8-chars-of-session-id>.log

    Returns the FileHandler so the caller can close it later with
    close_session_log().
    """
    _LOGS_DIR.mkdir(parents=True, exist_ok=True)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    short_id = session_id.replace("-", "")[:8]
    log_path = _LOGS_DIR / f"session_{ts}_{short_id}.log"

    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(JsonFormatter())
    handler.addFilter(_SessionStamper(session_id))

    logging.getLogger().addHandler(handler)
    return handler


def close_session_log(handler: logging.FileHandler) -> None:
    """Flush, detach, and close a session file handler."""
    logging.getLogger().removeHandler(handler)
    handler.flush()
    handler.close()


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
