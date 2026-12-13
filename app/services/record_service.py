"""Intake / lead records store."""
import logging
from datetime import datetime
from typing import List, Optional

from app.database import get_conn
from app.models.record import RecordCreate, RecordOut

log = logging.getLogger(__name__)


class RecordError(Exception):
    pass


def _row_to_record(row) -> RecordOut:
    return RecordOut(
        id=row["id"],
        agent_id=row["agent_id"],
        session_id=row["session_id"],
        caller_name=row["caller_name"],
        phone=row["phone"],
        address=row["address"],
        summary=row["summary"],
        needs_human=bool(row["needs_human"]),
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def create_record(payload: RecordCreate) -> RecordOut:
    now = datetime.now().astimezone().isoformat()
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO records (agent_id, session_id, caller_name, phone, address, summary, needs_human, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                payload.agent_id,
                payload.session_id,
                payload.caller_name.strip(),
                payload.phone.strip(),
                payload.address.strip(),
                payload.summary.strip(),
                1 if payload.needs_human else 0,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM records WHERE id = ?", (cur.lastrowid,)).fetchone()
        return _row_to_record(row)


def list_records(agent_id: Optional[str] = None) -> List[RecordOut]:
    with get_conn() as conn:
        if agent_id:
            rows = conn.execute(
                "SELECT * FROM records WHERE agent_id = ? ORDER BY id DESC",
                (agent_id,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM records ORDER BY id DESC").fetchall()
        return [_row_to_record(r) for r in rows]
