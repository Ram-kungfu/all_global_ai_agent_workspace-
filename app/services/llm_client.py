"""OpenAI-compatible LLM HTTP client with robust error handling."""
import logging
from typing import List, Optional

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)


class LLMError(Exception):
    pass


async def chat_completion(
    messages: List[dict],
    custom_api_key: Optional[str] = None,
    custom_model: Optional[str] = None,
) -> str:
    """
    Send messages to the LLM and return the assistant reply text.
    If custom_api_key is provided, it overrides the default LLM_API_KEY.
    Raises LLMError on failure.
    """
    settings = get_settings()

    # पहले custom_key चेक करें, फिर मास्टर key
    api_key = (custom_api_key or "").strip() or settings.llm_api_key
    model = (custom_model or "").strip() or settings.llm_model

    if not api_key:
        log.warning("No LLM API key available (custom or master) – offline fallback.")
        return _offline_fallback(messages)

    url = f"{settings.llm_base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": model,
        "messages": messages,
        "temperature": 0.4,
    }

    try:
        async with httpx.AsyncClient(timeout=settings.llm_timeout) as client:
            resp = await client.post(url, headers=headers, json=body)
    except httpx.HTTPError as exc:
        raise LLMError(f"Network error contacting LLM: {exc}") from exc

    if resp.status_code != 200:
        raise LLMError(f"LLM API error {resp.status_code}: {resp.text[:300]}")

    try:
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, ValueError) as exc:
        raise LLMError(f"Malformed LLM response: {exc}") from exc


def _offline_fallback(messages: List[dict]) -> str:
    """Deterministic reply when no API key is configured (dev/demo)."""
    last_user = next(
        (m["content"] for m in reversed(messages) if m["role"] == "user"),
        "",
    )
    return (
        "[offline-mode] आपका संदेश प्राप्त हुआ: "
        f"\"{last_user[:120]}\". "
        "LLM_API_KEY सेट करें असली जवाब पाने के लिए।"
    )
