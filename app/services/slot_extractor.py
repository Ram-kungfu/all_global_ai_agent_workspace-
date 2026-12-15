"""
Structured slot extraction. Supports per-agent custom schemas.
Never raises — returns {} on failure.
Now supports custom API key (BYOK).
"""
import json
import logging
import re
from typing import Any, Dict, List, Optional

from app.models.agent import DEFAULT_SLOT_SCHEMA
from app.services.llm_client import LLMError, chat_completion

log = logging.getLogger(__name__)

_EXTRACT_PROMPT = """You are a strict information extractor.
Read the conversation and output ONLY a valid JSON object matching this schema:
{schema}

RULES:
- Use empty string "" if a string field is not mentioned.
- For boolean fields (like needs_human), output true or false only.
- For numeric fields, output the number as a JSON number, or null if not mentioned.
- Do NOT invent values. Only what the user actually said.
- Output JSON only, no markdown, no explanation.

CONVERSATION:
{conversation}
"""


def _safe_json_parse(text: str) -> Dict[str, Any]:
    if not text:
        return {}
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                return {}
    return {}


def _coerce(schema: Dict[str, str], parsed: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, desc in schema.items():
        v = parsed.get(k, "")
        desc_l = (desc or "").lower()

        if k == "needs_human" or ("true" in desc_l and "false" in desc_l):
            if isinstance(v, bool):
                out[k] = v
            else:
                out[k] = str(v).strip().lower() in ("true", "yes", "1", "haan", "हाँ")
        elif "number" in desc_l or "numeric" in desc_l or "int" in desc_l:
            try:
                out[k] = int(float(v)) if v not in (None, "", "null") else None
            except (TypeError, ValueError):
                out[k] = None
        else:
            out[k] = str(v).strip() if v is not None else ""
    out.setdefault("needs_human", False)
    return out


def _keyword_fallback(text: str, schema: Dict[str, str]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, desc in schema.items():
        desc_l = (desc or "").lower()
        if k == "needs_human" or ("true" in desc_l and "false" in desc_l):
            out[k] = False
        elif "number" in desc_l or "numeric" in desc_l:
            out[k] = None
        else:
            out[k] = ""

    phone_match = re.search(r"(\+?\d[\d\s\-]{8,14}\d)", text)
    if phone_match and "phone" in schema:
        out["phone"] = re.sub(r"\D", "", phone_match.group(1))[-10:]

    lowered = text.lower()
    escalation_words = [
        "human", "manager", "complaint", "urgent", "emergency", "शिकायत",
        "इंसान", "मैनेजर", "तुरंत", "एमरजेंसी",
    ]
    if any(w in lowered for w in escalation_words):
        out["needs_human"] = True

    if "summary" in schema:
        out["summary"] = text.strip()[:200]
    return out


async def extract_slots(
    history: List[Dict[str, Any]],
    latest_user_message: str,
    custom_schema: Dict[str, str] | None = None,
    custom_api_key: Optional[str] = None,
) -> Dict[str, Any]:
    schema = custom_schema if custom_schema else DEFAULT_SLOT_SCHEMA

    convo_lines = []
    for m in history[-6:]:
        role = m.get("role", "user")
        content = str(m.get("content", ""))[:500]
        convo_lines.append(f"{role.upper()}: {content}")
    convo_lines.append(f"USER: {latest_user_message[:500]}")
    conversation = "\n".join(convo_lines)

    prompt = _EXTRACT_PROMPT.format(
        schema=json.dumps(schema, ensure_ascii=False, indent=2),
        conversation=conversation,
    )

    try:
        raw = await chat_completion(
            [
                {"role": "system", "content": "You output JSON only."},
                {"role": "user", "content": prompt},
            ],
            custom_api_key=custom_api_key,
        )
    except LLMError as exc:
        log.warning("Slot extraction LLM error: %s", exc)
        return _keyword_fallback(latest_user_message, schema)

    parsed = _safe_json_parse(raw)
    if not parsed:
        return _keyword_fallback(latest_user_message, schema)

    return _coerce(schema, parsed)
