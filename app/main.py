"""FastAPI entry point."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

from app.config import get_settings
from app.database import init_db
from app.routers import agents, chat, knowledge, records, voice, webhooks

logging.basicConfig(
    level=get_settings().log_level.upper(),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("app")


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
    version="1.2.0",
    lifespan=lifespan,
)

app.include_router(agents.router)
app.include_router(chat.router)
app.include_router(records.router)
app.include_router(knowledge.router)
app.include_router(webhooks.router)   # NEW
app.include_router(voice.router)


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
        "version": "1.2.0",
    }


@app.get("/", response_class=HTMLResponse)
def index():
    return """
    <!doctype html>
    <html><head><meta charset="utf-8"/><title>Master Workspace v1.2</title>
    <style>body{font-family:system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem}
    code{background:#f3f3f3;padding:2px 6px;border-radius:4px}
    .box{border:1px solid #ddd;border-radius:8px;padding:1rem;margin:.75rem 0}</style>
    </head><body>
    <h1>🧠 Master Workspace v1.2 — Webhook Alerts Active</h1>
    <div class="box"><b>API Docs:</b> <a href="/docs">/docs</a> |
    <b>Health:</b> <a href="/health">/health</a> |
    <b>Webhook status:</b> <a href="/webhooks/status">/webhooks/status</a></div>
    <div class="box"><b>New in v1.2:</b>
    <ul>
    <li><code>POST /webhooks/test</code> — send test alert</li>
    <li><code>GET /webhooks/status</code> — which channels configured</li>
    <li><code>GET /webhooks/logs</code> — recent deliveries</li>
    </ul>
    <b>Auto:</b> जब भी chat में <code>needs_human=true</code> होगा,
    Slack + Email + WhatsApp (जो configured हैं) पर alert जाएगा।</div>
    </body></html>
    """
