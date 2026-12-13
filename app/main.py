"""FastAPI entry point."""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import init_db
from app.routers import agents, chat, dashboard, knowledge, records, voice, webhooks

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
    if s.webhook_enabled:
        log.info(
            "Webhooks: slack=%s email=%s whatsapp=%s",
            s.slack_ready(), s.email_ready(), s.whatsapp_ready(),
        )
    yield
    log.info("Shutting down.")


app = FastAPI(
    title="All-in-One Multi-Agent Workspace",
    version="1.3.0",
    lifespan=lifespan,
)

# Static files (CSS, JS)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

# API routers
app.include_router(agents.router)
app.include_router(chat.router)
app.include_router(records.router)
app.include_router(knowledge.router)
app.include_router(webhooks.router)
app.include_router(voice.router)

# Dashboard (HTML) router — MUST BE LAST (has catch-all "/")
app.include_router(dashboard.router)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    log.exception("Unhandled error on %s: %s", request.url.path, exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})


@app.get("/health")
def health():
    s = get_settings()
    return {
        "status": "ok",
        "llm_configured": bool(s.llm_api_key),
        "rag_enabled": s.enable_rag,
        "slot_extraction_enabled": s.enable_slot_extraction,
        "webhook_enabled": s.webhook_enabled,
        "webhook_channels": {
            "slack": s.slack_ready(),
            "email": s.email_ready(),
            "whatsapp": s.whatsapp_ready(),
        },
        "version": "1.3.0",
    }
