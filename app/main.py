"""FastAPI entry point."""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import init_db
from app.routers import (
    agents, analytics, chat, dashboard, documents, knowledge, records, voice,
    webhooks, whatsapp,
)

logging.basicConfig(
    level=get_settings().log_level.upper(),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("app")

BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("Starting All-in-One Multi-Agent Workspace…")
    init_db()
    s = get_settings()
    if not s.llm_api_key:
        log.warning("LLM_API_KEY is not set – running in offline/demo mode.")
    log.info("Voice: enabled=%s ready=%s", s.voice_enabled, s.voice_ready())
    yield
    log.info("Shutting down.")


app = FastAPI(
    title="All-in-One Multi-Agent Workspace",
    version="1.7.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

app.include_router(agents.router)
app.include_router(chat.router)
app.include_router(records.router)
app.include_router(knowledge.router)
app.include_router(documents.router)
app.include_router(webhooks.router)
app.include_router(analytics.router)
app.include_router(whatsapp.router)
app.include_router(voice.router)
app.include_router(dashboard.router)


@app.get("/health")
def health():
    s = get_settings()
    return {
        "status": "ok",
        "version": "1.7.0",
        "voice_ready": s.voice_ready(),
        "whatsapp_inbound_ready": s.whatsapp_ready(),
    }
