from __future__ import annotations

from typing import Optional

from models.health import ComponentStatus, HealthComponent, HealthStatus
from services.client import health_check_transcription, health_check_vision


def get_health_status() -> HealthStatus:
    """
    Build a structured health status for the system.

    Reports each pipeline component separately so operators can identify
    exactly which step is failing: transcription vs. vision.
    """
    components: dict[str, HealthComponent] = {}

    t_ok, t_detail = health_check_transcription()
    components["transcription"] = HealthComponent(
        status=ComponentStatus.OK if t_ok else ComponentStatus.DOWN,
        detail=t_detail,
    )

    v_ok, v_detail = health_check_vision()
    components["vision"] = HealthComponent(
        status=ComponentStatus.OK if v_ok else ComponentStatus.DOWN,
        detail=v_detail,
    )

    # Aggregate: any DOWN → DOWN, any DEGRADED → DEGRADED, else OK
    overall_status = ComponentStatus.OK
    for comp in components.values():
        if comp.status == ComponentStatus.DOWN:
            overall_status = ComponentStatus.DOWN
            break
        if comp.status == ComponentStatus.DEGRADED and overall_status != ComponentStatus.DOWN:
            overall_status = ComponentStatus.DEGRADED

    return HealthStatus(status=overall_status, components=components)
