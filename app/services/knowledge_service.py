"""Hybrid RAG with embeddings + keyword fallback. Now includes documents."""
import json
import logging
import re
from datetime import datetime, timezone
from typing import List, Optional, Tuple

import numpy as np

from app.config import get_settings
from app.database import get_conn
from app.models.knowledge import KnowledgeCreate, KnowledgeOut
from app.services import embedding_client, vector_store

log = logging.getLogger(__name__)


class KnowledgeError(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[\w\u0900-\u097F]+", text.lower())
    return {w for w in words if len(w) >= 3}


def _row_to_out(row) -> KnowledgeOut:
    return KnowledgeOut(
        id=row["id"],
        agent_id=row["agent_id"],
        title=row["title"],
        content=row["content"],
        tags=[t for t in (row["tags"] or "").split(",") if t],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


async def add_knowledge(payload: KnowledgeCreate) -> KnowledgeOut:
    settings = get_settings()
    text_for_embed = f"{payload.title}\n{payload.content}\n{' '.join(payload.tags)}".strip()

    vec_blob: Optional[bytes] = None
    model_used = ""
    if settings.embeddings_ready():
        vec = await embedding_client.embed_one(text_for_embed)
        if vec is not None:
            vec_blob = vector_store.pack(vec)
            model_used = settings.embedding_model

    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO knowledge "
            "(agent_id, title, content, tags, embedding, embedding_model, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                payload.agent_id,
                payload.title.strip(),
                payload.content.strip(),
                ",".join(payload.tags),
                vec_blob,
                model_used,
                _now(),
            ),
        )
        row = conn.execute(
            "SELECT * FROM knowledge WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return _row_to_out(row)


def list_knowledge(agent_id: str | None = None) -> List[KnowledgeOut]:
    with get_conn() as conn:
        if agent_id:
            rows = conn.execute(
                "SELECT * FROM knowledge WHERE agent_id = ? AND doc_id IS NULL ORDER BY id DESC",
                (agent_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM knowledge WHERE doc_id IS NULL ORDER BY id DESC"
            ).fetchall()
        return [_row_to_out(r) for r in rows]


def delete_knowledge(k_id: int) -> None:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM knowledge WHERE id = ?", (k_id,))
        if cur.rowcount == 0:
            raise KnowledgeError(f"Knowledge id {k_id} not found.")


def _keyword_search(agent_id: str, query: str, top_k: int, max_chars: int) -> str:
    q_tokens = _tokens(query)
    if not q_tokens:
        return ""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, title, content, tags FROM knowledge WHERE agent_id = ?",
            (agent_id,),
        ).fetchall()

    scored: List[Tuple[int, dict]] = []
    for r in rows:
        doc_tokens = _tokens((r["title"] or "") + " " + r["content"] + " " + (r["tags"] or ""))
        overlap = len(q_tokens & doc_tokens)
        if overlap > 0:
            scored.append((overlap, dict(r)))
    if not scored:
        return ""
    scored.sort(key=lambda x: x[0], reverse=True)

    chunks, total = [], 0
    for _score, r in scored[:top_k]:
        piece = f"### {r['title'] or 'Info'}\n{r['content']}"
        if total + len(piece) > max_chars:
            break
        chunks.append(piece)
        total += len(piece)
    return "\n\n".join(chunks)


async def _embedding_search(agent_id: str, query: str, top_k: int, max_chars: int) -> Optional[str]:
    q_vec_list = await embedding_client.embed_one(query)
    if q_vec_list is None:
        return None
    q_vec = np.asarray(q_vec_list, dtype=np.float32)

    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, title, content, embedding FROM knowledge WHERE agent_id = ?",
            (agent_id,),
        ).fetchall()

    items: List[Tuple[int, Optional[np.ndarray]]] = []
    by_id: dict[int, dict] = {}
    for r in rows:
        by_id[r["id"]] = dict(r)
        items.append((r["id"], vector_store.unpack(r["embedding"])))

    hits = vector_store.top_k(q_vec, items, k=top_k)
    if not hits:
        return None

    chunks, total = [], 0
    for k_id, _score in hits:
        rec = by_id.get(k_id)
        if not rec:
            continue
        piece = f"### {rec['title'] or 'Info'}\n{rec['content']}"
        if total + len(piece) > max_chars:
            break
        chunks.append(piece)
        total += len(piece)
    return "\n\n".join(chunks) if chunks else None


async def search(agent_id: str, query: str, top_k: int | None = None) -> str:
    settings = get_settings()
    if not settings.enable_rag or not query or not query.strip():
        return ""
    top_k = top_k or settings.rag_top_k
    max_chars = settings.rag_max_chars

    if settings.embeddings_ready():
        try:
            result = await _embedding_search(agent_id, query, top_k, max_chars)
            if result:
                return result
        except Exception as exc:
            log.warning("Embedding search failed, falling back to keyword: %s", exc)

    try:
        return _keyword_search(agent_id, query, top_k, max_chars)
    except Exception as exc:
        log.warning("Keyword search failed: %s", exc)
        return ""
