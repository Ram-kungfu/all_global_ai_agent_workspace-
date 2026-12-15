"""FastAPI entry point — Master Workspace v1.7"""
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import init_db
from app.routers import (
    agents, analytics, chat, dashboard, documents, knowledge, phone_numbers,
    records, voice, webhooks, whatsapp,
)

# Logging setup
logging.basicConfig(
    level=get_settings().log_level.upper(),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("app")

BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("=" * 60)
    log.info("Starting Master Workspace v1.7…")
    log.info("=" * 60)
    
    # Initialize Database
    init_db()
    
    # Check configs on startup
    s = get_settings()
    if not s.llm_api_key:
        log.warning("LLM_API_KEY is not set – AI replies will use offline fallback mode.")
    
    log.info("LLM configured:      %s", bool(s.llm_api_key))
    log.info("Embeddings ready:    %s", s.embeddings_ready())
    log.info("Webhooks: slack=%s email=%s whatsapp=%s",
             s.slack_ready(), s.email_ready(), s.whatsapp_alert_ready())
    log.info("WhatsApp inbound:    %s", s.whatsapp_ready())
    log.info("Voice calls ready:   %s", s.voice_ready())
    log.info("DB path:             %s", s.resolved_db_path())
    log.info("=" * 60)
    
    yield
    
    log.info("Shutting down Master Workspace…")


app = FastAPI(
    title="All-in-One Multi-Agent Workspace",
    version="1.7.0",
    lifespan=lifespan,
)

# Mount static files
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

# Include all routers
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
app.include_router(phone_numbers.router)   # NEW


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    log.exception("Unhandled error on %s: %s", request.url.path, exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})


@app.get("/health")
def health():
    """Simple health check for Docker and uptime monitors."""
    return {
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.get("/health/full")
def health_full():
    """Detailed health check showing all system features."""
    s = get_settings()
    db_path = s.resolved_db_path()
    
    return {
        "status": "ok",
        "version": "1.7.0",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "db": {"path": str(db_path), "exists": db_path.exists()},
        "features": {
            "llm": bool(s.llm_api_key),
            "embeddings": s.embeddings_ready(),
            "rag": s.enable_rag,
            "slot_extraction": s.enable_slot_extraction,
            "webhook_alerts": s.webhook_enabled,
            "slack": s.slack_ready(),
            "email": s.email_ready(),
            "whatsapp_alerts": s.whatsapp_alert_ready(),
            "whatsapp_inbound": s.whatsapp_ready(),
            "voice_calls": s.voice_ready(),
        },
        "documents": {
            "max_mb": s.upload_max_mb,
            "chunk_size": s.chunk_size,
            "chunk_overlap": s.chunk_overlap,
        },
        "pid": os.getpid(),
    }
