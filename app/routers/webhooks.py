"""Webhook management endpoints (testing + logs)."""
import logging
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.config import get_settings
from app.database import get_conn
from app.services import webhook_service

log = logging.getLogger(__name__)
router = APIRouter(prefix="/webhooks", tags=["webhooks"])


class TestWebhookRequest(BaseModel):
    message: str = Field(default="🧪 Test alert from Master Workspace", max_length=1000)


@router.get("/status")
def webhook_status() -> Dict[str, Any]:
    """Check which channels are configured."""
    s = get_settings()
    return {
        "webhook_enabled": s.webhook_enabled,
        "slack_ready": s.slack_ready(),
        "email_ready": s.email_ready(),
        "whatsapp_ready": s.whatsapp_ready(),
    }


@router.post("/test")
async def test_webhook(payload: TestWebhookRequest) -> Dict[str, List[str]]:
    """Send a test message to all configured channels."""
    return await webhook_service.notify_escalation(
        agent_name="Test Agent",
        agent_id="test_agent",
        session_id="sess_test",
        record_id=None,
        slots={"caller_name": "Test", "phone": "0000000000",
               "summary": payload.message, "needs_human": True},
        last_message=payload.message,
    )


@router.get("/logs", response_model=List[Dict[str, Any]])
def webhook_logs(limit: int = 50) -> List[Dict[str, Any]]:
    """Recent webhook delivery logs."""
    limit = max(1, min(limit, 500))
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, channel, status, agent_id, record_id, session_id, error, created_at "
            "FROM webhook_logs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]
