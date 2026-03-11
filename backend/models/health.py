from __future__ import annotations

from enum import Enum
from typing import Dict, Optional

from pydantic import BaseModel


class ComponentStatus(str, Enum):
    OK = "ok"
    DEGRADED = "degraded"
    DOWN = "down"


class HealthComponent(BaseModel):
    status: ComponentStatus
    detail: Optional[str] = None


class HealthStatus(BaseModel):
    status: ComponentStatus
    components: Dict[str, HealthComponent]
