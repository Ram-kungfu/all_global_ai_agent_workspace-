"""Slack Incoming Webhook client."""
import logging

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)


class SlackError(Exception):
    pass


async def send_slack_message(text: str) -> None:
    """
    Send a plain text message to configured Slack webhook.
    Raises SlackError on failure.
    """
    settings = get_settings()
    if not settings.slack_ready():
        raise SlackError("Slack is not configured (SLACK_WEBHOOK_URL missing).")

    payload = {"text": text}

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(settings.slack_webhook_url, json=payload)
    except httpx.HTTPError as exc:
        raise SlackError(f"Slack network error: {exc}") from exc

    if resp.status_code not in (200, 204):
        raise SlackError(f"Slack returned {resp.status_code}: {resp.text[:200]}")
