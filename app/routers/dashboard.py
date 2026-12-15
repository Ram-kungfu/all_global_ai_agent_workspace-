"""HTML dashboard page routes."""
import logging
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

log = logging.getLogger(__name__)
router = APIRouter(tags=["dashboard"])

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def _ctx(request: Request, active: str, **kwargs) -> dict:
    return {"request": request, "active": active, **kwargs}


@router.get("/", response_class=HTMLResponse)
def page_dashboard(request: Request):
    return templates.TemplateResponse("dashboard.html", _ctx(request, "dashboard"))


@router.get("/dashboard/agents", response_class=HTMLResponse)
def page_agents(request: Request):
    return templates.TemplateResponse("agents.html", _ctx(request, "agents"))


@router.get("/dashboard/agents/{agent_id}", response_class=HTMLResponse)
def page_agent_detail(request: Request, agent_id: str):
    return templates.TemplateResponse(
        "agent_detail.html", _ctx(request, "agents", agent_id=agent_id)
    )


@router.get("/dashboard/records", response_class=HTMLResponse)
def page_records(request: Request):
    return templates.TemplateResponse("records.html", _ctx(request, "records"))


@router.get("/dashboard/chats", response_class=HTMLResponse)
def page_chats(request: Request):
    return templates.TemplateResponse("chats.html", _ctx(request, "chats"))


@router.get("/dashboard/chats/{session_id}", response_class=HTMLResponse)
def page_chat_detail(request: Request, session_id: str):
    return templates.TemplateResponse(
        "chat_detail.html", _ctx(request, "chats", session_id=session_id)
    )


@router.get("/dashboard/webhooks", response_class=HTMLResponse)
def page_webhooks(request: Request):
    return templates.TemplateResponse("webhooks.html", _ctx(request, "webhooks"))


@router.get("/dashboard/documents", response_class=HTMLResponse)
def page_documents(request: Request):
    return templates.TemplateResponse("documents.html", _ctx(request, "documents"))


@router.get("/dashboard/analytics", response_class=HTMLResponse)
def page_analytics(request: Request):
    return templates.TemplateResponse("analytics.html", _ctx(request, "analytics"))


@router.get("/dashboard/phone-numbers", response_class=HTMLResponse)
def page_phone_numbers(request: Request):
    return templates.TemplateResponse(
        "phone_numbers.html", _ctx(request, "phone_numbers")
    )
