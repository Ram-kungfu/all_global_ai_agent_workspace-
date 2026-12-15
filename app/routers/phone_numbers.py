"""Phone Numbers mapping — Bring Your Own Number (BYON)."""
import logging
import re
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.database import get_conn
from app.services import agent_service

log = logging.getLogger(__name__)
router = APIRouter(prefix="/phone-numbers", tags=["phone-numbers"])


class PhoneNumberCreate(BaseModel):
    phone: str = Field(..., min_length=5, max_length=20)
    agent_id: str = Field(..., min_length=2, max_length=64)
    client_name: str = Field(default="", max_length=120)


class PhoneNumberOut(BaseModel):
    phone: str
    agent_id: str
    client_name: str
    created_at: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalise(phone: str) -> str:
    """Store as +<digits>. Example: '+919876543210'."""
    cleaned = re.sub(r"[^\d+]", "", phone or "")
    if not cleaned.startswith("+"):
        cleaned = "+" + cleaned
    return cleaned


@router.get("", response_model=List[PhoneNumberOut])
def list_numbers() -> List[PhoneNumberOut]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT phone, agent_id, client_name, created_at FROM phone_numbers ORDER BY created_at DESC"
        ).fetchall()
    return [PhoneNumberOut(**dict(r)) for r in rows]


@router.post("", response_model=PhoneNumberOut, status_code=201)
def add_number(payload: PhoneNumberCreate) -> PhoneNumberOut:
    agent = agent_service.get_agent(payload.agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{payload.agent_id}' not found.")

    phone = _normalise(payload.phone)
    if len(phone) < 6:
        raise HTTPException(status_code=400, detail="Invalid phone number.")

    with get_conn() as conn:
        existing = conn.execute(
            "SELECT phone FROM phone_numbers WHERE phone = ?", (phone,)
        ).fetchone()
        if existing:
            raise HTTPException(status_code=400, detail=f"Phone {phone} already mapped.")

        conn.execute(
            "INSERT INTO phone_numbers (phone, agent_id, client_name, created_at) "
            "VALUES (?, ?, ?, ?)",
            (phone, payload.agent_id, payload.client_name.strip(), _now()),
        )
    return PhoneNumberOut(
        phone=phone,
        agent_id=payload.agent_id,
        client_name=payload.client_name.strip(),
        created_at=_now(),
    )


@router.delete("/{phone:path}", status_code=204)
def delete_number(phone: str) -> None:
    phone_norm = _normalise(phone)
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM phone_numbers WHERE phone = ?", (phone_norm,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail=f"Phone {phone_norm} not found.")


def lookup_agent_by_phone(to_number: str) -> str | None:
    """
    Helper used by voice router — find agent_id for a given To number.
    Returns None if not mapped.
    """
    phone = _normalise(to_number)
    with get_conn() as conn:
        row = conn.execute(
            "SELECT agent_id FROM phone_numbers WHERE phone = ?", (phone,)
        ).fetchone()
    return row["agent_id"] if row else None
