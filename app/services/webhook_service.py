"""
Webhook dispatcher — sends escalation alerts via Slack, Email, WhatsApp.
All channels run in parallel. Any channel can be disabled by leaving its
config empty. Errors are logged to webhook_logs but never propagate.
"""
import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List

from app.config import get_settings
from app.database import get_conn
from app.services.email_client import EmailError, send_email
from app.services.slack_client import SlackError, send_slack_message
from app.services.whatsapp_client import WhatsAppError, send_whatsapp

log = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _log_webhook(
    channel: str,
    status: str,
    agent_id: str,
    record_id: int | None,
    session_id: str,
    payload: Dict[str, Any],
    error: str = "",
) -> None:
    try:
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO webhook_logs "
                "(channel, status, agent_id, record_id, session_id, payload, error, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    channel,
                    status,
                    agent_id,
                    record_id,
                    session_id,
                    json.dumps(payload, ensure_ascii=False)[:4000],
                    error[:1000],
                    _now(),
                ),
            )
    except Exception as exc:
        log.warning("Failed to log webhook: %s", exc)


def _build_message(
    agent_name: str,
    agent_id: str,
    session_id: str,
    record_id: int | None,
    slots: Dict[str, Any],
    last_message: str,
) -> str:
    name = slots.get("caller_name", "") or "(unknown)"
    phone = slots.get("phone", "") or "(unknown)"
    summary = slots.get("summary", "") or last_message[:200]
    record_line = f"Record #{record_id}" if record_id else "Record: (not created)"

    return (
        f"🚨 ESCALATION — {agent_name}\n"
        f"\n"
        f"👤 Customer: {name}\n"
        f"📞 Phone: {phone}\n"
        f"📝 Reason: {summary}\n"
        f"\n"
        f"🤖 Agent: {agent_id}\n"
        f"🔗 Session: {session_id}\n"
        f"📋 {record_line}\n"
        f"\n"
        f"💬 Last message: \"{last_message[:300]}\"\n"
        f"\n"
        f"⏰ {_now()}"
    )


async def _try_slack(text: str, ctx: Dict[str, Any]) -> None:
    if not get_settings().slack_ready():
        return
    try:
        await send_slack_message(text)
        _log_webhook("slack", "ok", **ctx)
        log.info("Slack alert sent (agent=%s, session=%s)", ctx["agent_id"], ctx["session_id"])
    except SlackError as exc:
        _log_webhook("slack", "error", **ctx, error=str(exc))
        log.warning("Slack alert failed: %s", exc)


async def _try_email(text: str, ctx: Dict[str, Any]) -> None:
    if not get_settings().email_ready():
        return
    try:
        subject = f"[ESCALATION] {ctx['agent_id']} — {ctx['session_id']}"
        await send_email(subject=subject, body=text)
        _log_webhook("email", "ok", **ctx)
        log.info("Email alert sent (agent=%s)", ctx["agent_id"])
    except EmailError as exc:
        _log_webhook("email", "error", **ctx, error=str(exc))
        log.warning("Email alert failed: %s", exc)


async def _try_whatsapp(text: str, ctx: Dict[str, Any]) -> None:
    if not get_settings().whatsapp_ready():
        return
    try:
        await send_whatsapp(text)
        _log_webhook("whatsapp", "ok", **ctx)
        log.info("WhatsApp alert sent (agent=%s)", ctx["agent_id"])
    except WhatsAppError as exc:
        _log_webhook("whatsapp", "error", **ctx, error=str(exc))
        log.warning("WhatsApp alert failed: %s", exc)


async def notify_escalation(
    agent_name: str,
    agent_id: str,
    session_id: str,
    record_id: int | None,
    slots: Dict[str, Any],
    last_message: str,
) -> Dict[str, List[str]]:
    """
    Fire all configured channels in parallel.
    Returns {"sent": [...], "failed": [...], "skipped": [...]}.
    NEVER raises.
    """
    settings = get_settings()
    result: Dict[str, List[str]] = {"sent": [], "failed": [], "skipped": []}

    if not settings.webhook_enabled:
        result["skipped"] = ["all (webhook disabled)"]
        return result

    text = _build_message(agent_name, agent_id, session_id, record_id, slots, last_message)

    ctx = {
        "agent_id": agent_id,
        "record_id": record_id,
        "session_id": session_id,
        "payload": {"slots": slots, "last_message": last_message[:500]},
    }

    tasks = {}
    if settings.slack_ready():
        tasks["slack"] = _try_slack(text, ctx)
    else:
        result["skipped"].append("slack")
    if settings.email_ready():
        tasks["email"] = _try_email(text, ctx)
    else:
        result["skipped"].append("email")
    if settings.whatsapp_ready():
        tasks["whatsapp"] = _try_whatsapp(text, ctx)
    else:
        result["skipped"].append("whatsapp")

    if not tasks:
        log.info("No webhook channel configured — escalation not notified.")
        return result

    done = await asyncio.gather(*tasks.values(), return_exceptions=True)

    for channel, outcome in zip(tasks.keys(), done):
        if isinstance(outcome, Exception):
            result["failed"].append(channel)
        else:
            result["sent"].append(channel)

    return result
