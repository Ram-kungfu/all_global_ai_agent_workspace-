"""
Analytics aggregator: computes metrics from existing tables.
All functions are read-only and safe to call frequently.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from app.database import get_conn

log = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _days_ago_iso(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


# -------------------- OVERVIEW --------------------
def overview(days: int = 30) -> Dict[str, Any]:
    """High-level KPIs for the last N days."""
    since = _days_ago_iso(days)
    with get_conn() as conn:
        agents_total = conn.execute("SELECT COUNT(*) c FROM agents").fetchone()["c"]
        agents_active = conn.execute(
            "SELECT COUNT(*) c FROM agents WHERE active = 1"
        ).fetchone()["c"]

        sessions = conn.execute(
            "SELECT COUNT(*) c FROM sessions WHERE created_at >= ?", (since,)
        ).fetchone()["c"]

        messages = conn.execute(
            "SELECT COUNT(*) c FROM messages WHERE created_at >= ?", (since,)
        ).fetchone()["c"]

        records = conn.execute(
            "SELECT COUNT(*) c FROM records WHERE created_at >= ?", (since,)
        ).fetchone()["c"]

        escalations = conn.execute(
            "SELECT COUNT(*) c FROM records WHERE needs_human = 1 AND created_at >= ?",
            (since,),
        ).fetchone()["c"]

        knowledge = conn.execute(
            "SELECT COUNT(*) c FROM knowledge"
        ).fetchone()["c"]

        documents = conn.execute(
            "SELECT COUNT(*) c FROM documents WHERE status = 'ready'"
        ).fetchone()["c"]

        webhook_ok = conn.execute(
            "SELECT COUNT(*) c FROM webhook_logs WHERE status = 'ok' AND created_at >= ?",
            (since,),
        ).fetchone()["c"]

        webhook_err = conn.execute(
            "SELECT COUNT(*) c FROM webhook_logs WHERE status = 'error' AND created_at >= ?",
            (since,),
        ).fetchone()["c"]

    escalation_rate = (escalations / records * 100) if records else 0.0
    avg_msgs_per_session = (messages / sessions) if sessions else 0.0

    return {
        "period_days": days,
        "agents": {"total": agents_total, "active": agents_active},
        "sessions": sessions,
        "messages": messages,
        "records": records,
        "escalations": escalations,
        "escalation_rate": round(escalation_rate, 2),
        "avg_messages_per_session": round(avg_msgs_per_session, 2),
        "knowledge_entries": knowledge,
        "documents_ready": documents,
        "webhooks": {"ok": webhook_ok, "error": webhook_err},
    }


# -------------------- TIME SERIES --------------------
def daily_series(days: int = 30) -> List[Dict[str, Any]]:
    """
    Returns list of {date: 'YYYY-MM-DD', sessions, messages, records, escalations}
    for each day in the last N days (includes zero-days).
    """
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=days - 1)
    buckets = {}
    cur = start
    while cur <= end:
        buckets[cur.isoformat()] = {
            "date": cur.isoformat(),
            "sessions": 0, "messages": 0, "records": 0, "escalations": 0,
        }
        cur += timedelta(days=1)

    since = _days_ago_iso(days)
    with get_conn() as conn:
        # sessions
        for row in conn.execute(
            "SELECT DATE(created_at) d, COUNT(*) c FROM sessions "
            "WHERE created_at >= ? GROUP BY DATE(created_at)", (since,)
        ):
            if row["d"] in buckets:
                buckets[row["d"]]["sessions"] = row["c"]
        # messages
        for row in conn.execute(
            "SELECT DATE(created_at) d, COUNT(*) c FROM messages "
            "WHERE created_at >= ? GROUP BY DATE(created_at)", (since,)
        ):
            if row["d"] in buckets:
                buckets[row["d"]]["messages"] = row["c"]
        # records
        for row in conn.execute(
            "SELECT DATE(created_at) d, COUNT(*) c FROM records "
            "WHERE created_at >= ? GROUP BY DATE(created_at)", (since,)
        ):
            if row["d"] in buckets:
                buckets[row["d"]]["records"] = row["c"]
        # escalations
        for row in conn.execute(
            "SELECT DATE(created_at) d, COUNT(*) c FROM records "
            "WHERE needs_human = 1 AND created_at >= ? GROUP BY DATE(created_at)",
            (since,),
        ):
            if row["d"] in buckets:
                buckets[row["d"]]["escalations"] = row["c"]

    return list(buckets.values())


# -------------------- PER AGENT --------------------
def per_agent_stats(days: int = 30) -> List[Dict[str, Any]]:
    since = _days_ago_iso(days)
    with get_conn() as conn:
        agents = conn.execute(
            "SELECT id, name, active FROM agents ORDER BY name"
        ).fetchall()

        result = []
        for a in agents:
            aid = a["id"]
            sessions = conn.execute(
                "SELECT COUNT(*) c FROM sessions WHERE agent_id = ? AND created_at >= ?",
                (aid, since),
            ).fetchone()["c"]
            messages = conn.execute(
                "SELECT COUNT(*) c FROM messages m JOIN sessions s ON m.session_id = s.id "
                "WHERE s.agent_id = ? AND m.created_at >= ?", (aid, since)
            ).fetchone()["c"]
            records = conn.execute(
                "SELECT COUNT(*) c FROM records WHERE agent_id = ? AND created_at >= ?",
                (aid, since),
            ).fetchone()["c"]
            escalations = conn.execute(
                "SELECT COUNT(*) c FROM records WHERE agent_id = ? AND needs_human = 1 "
                "AND created_at >= ?", (aid, since)
            ).fetchone()["c"]
            knowledge = conn.execute(
                "SELECT COUNT(*) c FROM knowledge WHERE agent_id = ?", (aid,)
            ).fetchone()["c"]

            escalation_rate = (escalations / records * 100) if records else 0.0
            result.append({
                "agent_id": aid,
                "name": a["name"],
                "active": bool(a["active"]),
                "sessions": sessions,
                "messages": messages,
                "records": records,
                "escalations": escalations,
                "escalation_rate": round(escalation_rate, 1),
                "knowledge": knowledge,
            })
    return result


# -------------------- TOP ESCALATION REASONS --------------------
def top_escalation_reasons(days: int = 30, limit: int = 8) -> List[Dict[str, Any]]:
    """Group escalations by keyword from summary (crude but useful)."""
    since = _days_ago_iso(days)
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT agent_id, summary FROM records "
            "WHERE needs_human = 1 AND created_at >= ? AND summary != ''",
            (since,),
        ).fetchall()

    # Simple keyword bucket
    buckets: Dict[str, int] = {}
    keywords = [
        ("manager", ["manager", "मैनेजर"]),
        ("complaint", ["complaint", "शिकायत", "grievance"]),
        ("refund", ["refund", "return", "वापस"]),
        ("urgent", ["urgent", "emergency", "तुरंत", "एमरजेंसी"]),
        ("pricing", ["price", "cost", "fees", "कीमत", "फीस"]),
        ("availability", ["available", "availability", "slot", "उपलब्ध"]),
        ("human", ["human", "person", "इंसान", "बंदा"]),
        ("other", []),
    ]
    for r in rows:
        text = (r["summary"] or "").lower()
        matched = False
        for label, kws in keywords:
            if not kws:
                continue
            if any(k in text for k in kws):
                buckets[label] = buckets.get(label, 0) + 1
                matched = True
                break
        if not matched:
            buckets["other"] = buckets.get("other", 0) + 1

    items = [{"reason": k, "count": v} for k, v in buckets.items()]
    items.sort(key=lambda x: x["count"], reverse=True)
    return items[:limit]


# -------------------- RECENT ACTIVITY --------------------
def recent_activity(limit: int = 15) -> List[Dict[str, Any]]:
    """Mixed feed: recent records + webhooks."""
    with get_conn() as conn:
        items = []

        for r in conn.execute(
            "SELECT id, agent_id, caller_name, summary, needs_human, created_at "
            "FROM records ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall():
            items.append({
                "type": "record",
                "id": r["id"],
                "agent_id": r["agent_id"],
                "title": r["caller_name"] or "(unnamed)",
                "detail": r["summary"] or "",
                "flag": "escalation" if r["needs_human"] else "auto",
                "created_at": r["created_at"],
            })

        for w in conn.execute(
            "SELECT id, channel, status, agent_id, error, created_at "
            "FROM webhook_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall():
            items.append({
                "type": "webhook",
                "id": w["id"],
                "agent_id": w["agent_id"],
                "title": f"{w['channel']} → {w['status']}",
                "detail": w["error"] or "",
                "flag": "error" if w["status"] == "error" else "ok",
                "created_at": w["created_at"],
            })

    items.sort(key=lambda x: x["created_at"], reverse=True)
    return items[:limit]
