from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from health_check import get_health_status
from logging_config import get_logger
from models.health import ComponentStatus


router = APIRouter()
logger = get_logger(__name__)


@router.get("/health")
async def health() -> JSONResponse:
    """
    Rich health check endpoint reporting per-component status.
    Runs the blocking probe in a threadpool to avoid stalling the event loop.
    """
    status = await run_in_threadpool(get_health_status)

    logger.info(
        "Health check",
        extra={
            "event": "health_check",
            "overall_status": status.status.value,
            "components": {k: v.status.value for k, v in status.components.items()},
        },
    )

    http_status = 200 if status.status == ComponentStatus.OK else 503
    return JSONResponse(status.model_dump(), status_code=http_status)
