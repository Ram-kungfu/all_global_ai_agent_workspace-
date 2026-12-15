"""
Chat orchestration with AUTO-MULTI-AGENT detection + BYOK (custom API key support).
"""
import json
import logging
import re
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
        parts.append(
            "\nSTRICT RULES (follow always):\n" + "\n".join(f"- {r}" for r in agent.rules)
        )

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

    if not any([name, phone, address, summary, needs_human]):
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


def is_complex_question(text: str) -> bool:
    text = text.lower()
    if len(text.split()) > 30:
        return True
    complex_keywords = [
        "medical", "doctor", "legal", "law", "court", "code", "bug", "error",
        "surgery", "medicine", "contract", "analysis", "why", "explain in detail",
        "दवा", "डॉक्टर", "इलाज", "कानून", "कोर्ट", "कोड", "गलती", "विस्तार",
        "क्यों", "समझाओ",
    ]
    if any(kw in text for kw in complex_keywords):
        return True
    if text.count("?") >= 2:
        return True
    return False


async def handle_chat(
    agent_id: str,
    session_id: str | None,
    user_message: str,
    use_multi_agent: bool = False,
) -> dict:
    agent = agent_service.get_agent(agent_id)
    if not agent:
        raise ChatError(f"Agent '{agent_id}' not found.")
    if not agent.active:
        raise ChatError(f"Agent '{agent_id}' is inactive.")

    sid = _ensure_session(session_id, agent_id)
    history = _load_history(sid)
    _save_message(sid, "user", user_message)

    settings = get_settings()

    # ---- Custom API key (BYOK) resolve ----
    custom_key: str = (getattr(agent, "custom_llm_api_key", "") or "").strip()
    if custom_key:
        log.info("Using CUSTOM LLM API key for agent '%s'", agent_id)
    else:
        log.info("Using MASTER LLM API key for agent '%s'", agent_id)

    rag_context = ""
    if settings.enable_rag and agent.use_rag:
        try:
            rag_context = await knowledge_service.search(agent_id, user_message)
        except Exception as exc:
            log.warning("RAG search failed (non-fatal): %s", exc)

    multi_steps = None

    final_use_multi = use_multi_agent or is_complex_question(user_message)

    if final_use_multi:
        log.info("Triggering Multi-Agent for complex question.")
        try:
            from app.services import multi_agent_service  # lazy import — safe
            multi_result = await multi_agent_service.run_multi_agent_debate(
                agent_id,
                user_message,
                custom_api_key=custom_key or None,
            )
            reply = multi_result["final_answer"]
            multi_steps = multi_result["steps"]
        except Exception as exc:
            log.warning("Multi-agent failed, falling back to single-agent: %s", exc)
            messages = _build_messages(agent, history, user_message, rag_context)
            try:
                reply = await chat_completion(messages, custom_api_key=custom_key or None)
            except LLMError as llm_exc:
                log.error("LLM failure (fallback): %s", llm_exc)
                reply = "क्षमा करें, अभी जवाब नहीं मिल पाया।"
    else:
        log.info("Normal single-agent reply.")
        messages = _build_messages(agent, history, user_message, rag_context)
        try:
            reply = await chat_completion(messages, custom_api_key=custom_key or None)
        except LLMError as exc:
            log.error("LLM failure: %s", exc)
            reply = "क्षमा करें, अभी जवाब नहीं मिल पाया।"

    _save_message(sid, "assistant", reply)

    slots: Dict[str, Any] = {}
    record_id: int | None = None
    if settings.enable_slot_extraction:
        try:
            schema = agent.custom_slots if agent.custom_slots else None
            slots = await slot_extractor.extract_slots(
                history,
                user_message,
                schema,
                custom_api_key=custom_key or None,
            )
            record_id = _auto_create_record(agent_id, sid, slots)
        except Exception as exc:
            log.warning("Slot extraction/record failed (non-fatal): %s", exc)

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
        "multi_agent_steps": multi_steps,
    }


def get_session_history(session_id: str) -> List[MessageOut]:
    rows = _load_history(session_id)
    return [
        MessageOut(role=r["role"], content=r["content"], created_at=r["created_at"])
        for r in rows
    ]


def list_sessions(agent_id: str | None = None) -> List[dict]:
    try:
        with get_conn() as conn:
            if agent_id:
                rows = conn.execute(
                    "SELECT id, agent_id, created_at FROM sessions WHERE agent_id = ? ORDER BY created_at DESC",
                    (agent_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, agent_id, created_at FROM sessions ORDER BY created_at DESC"
                ).fetchall()
            return [dict(r) for r in rows]
    except Exception as exc:
        log.warning("list_sessions failed: %s", exc)
        return []
