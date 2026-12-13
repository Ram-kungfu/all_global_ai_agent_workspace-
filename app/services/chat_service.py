"""
Chat orchestration: history + RAG + LLM + slots + auto record + escalation webhooks.
"""
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from app.config import get_settings
from app.database import get_conn
from app.models.chat import MessageOut
from app.services import agent_service, knowledge_service, slot_extractor, webhook_service
from app.services.llm_client import LLMError, chat_completion

log = logging.getLogger(__name__)


class ChatError(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ensure_session(session_id: str | None, agent_id: str) -> str:
    with get_conn() as conn:
        if session_id:
            row = conn.execute(
                "SELECT id FROM sessions WHERE id = ? AND agent_id = ?",
                (session_id, agent_id),
            ).fetchone()
            if row:
                return session_id
            try:
                conn.execute(
                    "INSERT INTO sessions (id, agent_id, created_at) VALUES (?, ?, ?)",
                    (session_id, agent_id, _now()),
                )
                return session_id
            except Exception as exc:
                raise ChatError(f"Failed to create session: {exc}") from exc
        new_id = f"sess_{uuid.uuid4().hex[:16]}"
        conn.execute(
            "INSERT INTO sessions (id, agent_id, created_at) VALUES (?, ?, ?)",
            (new_id, agent_id, _now()),
        )
        return new_id


def _load_history(session_id: str) -> List[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT role, content, created_at FROM messages "
            "WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
        return [
            {"role": r["role"], "content": r["content"], "created_at": r["created_at"]}
            for r in rows
        ]


def _save_message(session_id: str, role: str, content: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO messages (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (session_id, role, content, _now()),
        )


def _build_messages(agent, history: List[dict], user_message: str, rag_context: str) -> List[dict]:
    lang_note = ", ".join(agent.languages)
    parts = [agent.system_prompt]

    if agent.rules:
        parts.append("\nSTRICT RULES (follow always):\n" + "\n".join(f"- {r}" for r in agent.rules))

    esc = agent.escalation or {}
    if esc:
        esc_text = "ESCALATION POLICY:\n"
        if esc.get("keywords"):
            esc_text += (
                "- If user says any of: "
                + ", ".join(str(k) for k in esc["keywords"])
                + " → set needs_human=true and say a human will call back.\n"
            )
        if esc.get("max_turns"):
            esc_text += f"- Keep conversation under {esc['max_turns']} turns; then escalate.\n"
        if esc.get("urgent_phrases"):
            esc_text += (
                "- URGENT if user mentions: "
                + ", ".join(str(k) for k in esc["urgent_phrases"])
                + " → escalate immediately.\n"
            )
        parts.append("\n" + esc_text)

    if rag_context:
        parts.append("\nCOMPANY KNOWLEDGE (use this to answer, do NOT invent):\n" + rag_context)

    parts.append(
        f"\nSupported languages: {lang_note}. Always respond in the same language the user writes in."
    )

    msgs = [{"role": "system", "content": "\n".join(parts)}]
    for h in history:
        if h["role"] in ("user", "assistant"):
            msgs.append({"role": h["role"], "content": h["content"]})
    msgs.append({"role": "user", "content": user_message})
    return msgs


def _auto_create_record(agent_id: str, session_id: str, slots: Dict[str, Any]) -> int | None:
    name = str(slots.get("caller_name") or "").strip()
    phone = str(slots.get("phone") or "").strip()
    address = str(slots.get("address") or "").strip()
    summary = str(slots.get("summary") or "").strip()
    needs_human = bool(slots.get("needs_human"))

    meaningful = any([name, phone, address, summary, needs_human])
    if not meaningful:
        return None

    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO records "
            "(agent_id, session_id, caller_name, phone, address, summary, needs_human, "
            "source, slots_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 'chat', ?, ?)",
            (
                agent_id,
                session_id,
                name,
                phone,
                address,
                summary,
                1 if needs_human else 0,
                json.dumps(slots, ensure_ascii=False),
                _now(),
            ),
        )
        return cur.lastrowid


async def handle_chat(agent_id: str, session_id: str | None, user_message: str) -> dict:
    agent = agent_service.get_agent(agent_id)
    if not agent:
        raise ChatError(f"Agent '{agent_id}' not found.")
    if not agent.active:
        raise ChatError(f"Agent '{agent_id}' is inactive.")

    sid = _ensure_session(session_id, agent_id)
    history = _load_history(sid)
    _save_message(sid, "user", user_message)

    settings = get_settings()

    rag_context = ""
    if settings.enable_rag and agent.use_rag:
        try:
            rag_context = await knowledge_service.search(agent_id, user_message)
        except Exception as exc:
            log.warning("RAG search failed (non-fatal): %s", exc)

    messages = _build_messages(agent, history, user_message, rag_context)

    try:
        reply = await chat_completion(messages)
    except LLMError as exc:
        log.error("LLM failure: %s", exc)
        reply = (
            "क्षमा करें, अभी तकनीकी समस्या के कारण जवाब नहीं मिल पाया। "
            f"(error: {str(exc)[:120]})"
        )

    _save_message(sid, "assistant", reply)

    slots: Dict[str, Any] = {}
    record_id: int | None = None
    if settings.enable_slot_extraction:
        try:
            schema = agent.custom_slots if agent.custom_slots else None
            slots = await slot_extractor.extract_slots(history, user_message, schema)
            record_id = _auto_create_record(agent_id, sid, slots)
        except Exception as exc:
            log.warning("Slot extraction/record failed (non-fatal): %s", exc)

    # Fire escalation webhooks if needs_human
    webhook_result: Dict[str, List[str]] = {"sent": [], "failed": [], "skipped": []}
    if slots.get("needs_human"):
        try:
            webhook_result = await webhook_service.notify_escalation(
                agent_name=agent.name,
                agent_id=agent_id,
                session_id=sid,
                record_id=record_id,
                slots=slots,
                last_message=user_message,
            )
        except Exception as exc:
            log.warning("Webhook notify failed (non-fatal): %s", exc)

    full_history = _load_history(sid)
    history_out = [
        MessageOut(role=h["role"], content=h["content"], created_at=h["created_at"])
        for h in full_history
    ]

    return {
        "session_id": sid,
        "agent_id": agent_id,
        "reply": reply,
        "history": history_out,
        "extracted_slots": slots,
        "needs_human": bool(slots.get("needs_human")),
        "record_id": record_id,
        "webhook_status": webhook_result,
  }
