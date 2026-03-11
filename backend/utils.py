from __future__ import annotations

import base64
from typing import Optional

from logging_config import get_logger


logger = get_logger(__name__)


def decode_data_url(data_url: str) -> Optional[bytes]:
    """Decode a base64 data URL to raw bytes. Returns None on failure."""
    if not data_url:
        return None
    try:
        _, b64data = data_url.split(",", 1)
        return base64.b64decode(b64data)
    except Exception:
        logger.exception("Failed to decode data URL", extra={"event": "data_url_decode_error"})
        return None


def data_url_mime_type(data_url: str, default: str = "application/octet-stream") -> str:
    """Extract the MIME type from a data URL header."""
    if not data_url.startswith("data:"):
        return default
    try:
        metadata = data_url.split(",", 1)[0]
        mime_type = metadata[5:].split(";", 1)[0].strip()
        return mime_type or default
    except Exception:
        return default
