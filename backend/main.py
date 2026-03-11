from pathlib import Path

from dotenv import load_dotenv

# Load .env from backend/ before any local imports that read env vars
load_dotenv(Path(__file__).resolve().parent / ".env")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from logging_config import configure_logging, get_logger
from routers import health as health_router
from routers import conversation as conversation_router


configure_logging()
logger = get_logger(__name__)

app = FastAPI(title="Conversational Vision Assistant")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router.router)
app.include_router(conversation_router.router)
