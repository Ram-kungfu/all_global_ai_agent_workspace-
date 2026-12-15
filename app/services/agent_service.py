"""Agent CRUD operations."""
import json
import logging
import sqlite3
from datetime import datetime, timezone
from typing import List, Optional

from app.database import get_conn
from app.models.agent import AgentCreate, AgentOut, AgentUpdate

log = logging.getLogger(__name__)


class AgentError(Exception):
    pass


def _row_to_agent(row: sqlite3.Row) -> AgentOut:
    return AgentOut(
        id=row["id"],
        name=row["name"],
        purpose=row["purpose"],
        system_prompt=row["system_prompt"],
        languages=json.loads(row["languages"]),
        rules=json.loads(row["rules"] or "[]"),
        escalation=json.loads(row["escalation"] or "{}"),
        custom_slots=json.loads(row["custom_slots"] or "{}"),
        use_rag=bool(row["use_rag"]),
        active=bool(row["active"]),
        custom_llm_api_key=row["custom_llm_api_key"] or "",
        custom_elevenlabs_key=row["custom_elevenlabs_key"] or "",
        ivr_digit=row["ivr_digit"] or "",
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def create_agent(payload: AgentCreate) -> AgentOut:
    with get_conn() as conn:
        if conn.execute("SELECT id FROM agents WHERE id = ?", (payload.id,)).fetchone():
            raise AgentError(f"Agent with id '{payload.id}' already exists.")
        now = datetime.now(timezone.utc).isoformat()
        try:
            conn.execute(
                "INSERT INTO agents "
                "(id, name, purpose, system_prompt, languages, rules, escalation, "
                "custom_slots, use_rag, active, custom_llm_api_key, custom_elevenlabs_key, "
                "ivr_digit, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)",
                (
                    payload.id,
                    payload.name,
                    payload.purpose,
                    payload.system_prompt,
                    json.dumps(payload.languages, ensure_ascii=False),
                    json.dumps(payload.rules, ensure_ascii=False),
                    json.dumps(payload.escalation, ensure_ascii=False),
                    json.dumps(payload.custom_slots, ensure_ascii=False),
                    1 if payload.use_rag else 0,
                    payload.custom_llm_api_key.strip(),
                    payload.custom_elevenlabs_key.strip(),
                    payload.ivr_digit.strip(),
                    now,
                ),
            )
        except sqlite3.Error as exc:
            raise AgentError(f"DB error: {exc}") from exc
        row = conn.execute("SELECT * FROM agents WHERE id = ?", (payload.id,)).fetchone()
        return _row_to_agent(row)


def list_agents() -> List[AgentOut]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM agents ORDER BY created_at DESC").fetchall()
        return [_row_to_agent(r) for r in rows]


def get_agent(agent_id: str) -> Optional[AgentOut]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM agents WHERE id = ?", (agent_id,)).fetchone()
        return _row_to_agent(row) if row else None


def update_agent(agent_id: str, payload: AgentUpdate) -> AgentOut:
    existing = get_agent(agent_id)
    if not existing:
        raise AgentError(f"Agent '{agent_id}' not found.")

    fields, values = [], []
    for f in ("name", "purpose", "system_prompt"):
        v = getattr(payload, f)
        if v is not None:
            fields.append(f"{f} = ?")
            values.append(v)
    if payload.languages is not None:
        fields.append("languages = ?")
        values.append(json.dumps(payload.languages, ensure_ascii=False))
    if payload.rules is not None:
        fields.append("rules = ?")
        values.append(json.dumps(payload.rules, ensure_ascii=False))
    if payload.escalation is not None:
        fields.append("escalation = ?")
        values.append(json.dumps(payload.escalation, ensure_ascii=False))
    if payload.custom_slots is not None:
        cs = dict(payload.custom_slots)
        cs.setdefault(
            "needs_human",
            "true if user asks for a human, is angry, or the case is urgent",
        )
        fields.append("custom_slots = ?")
        values.append(json.dumps(cs, ensure_ascii=False))
    if payload.use_rag is not None:
        fields.append("use_rag = ?")
        values.append(1 if payload.use_rag else 0)
    if payload.active is not None:
        fields.append("active = ?")
        values.append(1 if payload.active else 0)
    if payload.custom_llm_api_key is not None:
        fields.append("custom_llm_api_key = ?")
        values.append(payload.custom_llm_api_key.strip())
    if payload.custom_elevenlabs_key is not None:
        fields.append("custom_elevenlabs_key = ?")
        values.append(payload.custom_elevenlabs_key.strip())
    if payload.ivr_digit is not None:
        fields.append("ivr_digit = ?")
        values.append(payload.ivr_digit.strip())

    if not fields:
        return existing

    values.append(agent_id)
    with get_conn() as conn:
        conn.execute(f"UPDATE agents SET {', '.join(fields)} WHERE id = ?", values)
        row = conn.execute("SELECT * FROM agents WHERE id = ?", (agent_id,)).fetchone()
        return _row_to_agent(row)


def delete_agent(agent_id: str) -> None:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM agents WHERE id = ?", (agent_id,))
        if cur.rowcount == 0:
            raise AgentError(f"Agent '{agent_id}' not found.")
