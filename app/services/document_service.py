"""
Upload pipeline: extract text → chunk → embed each chunk → save to knowledge.
All steps are async-safe and log failures without breaking uploads.
"""
import asyncio
import logging
from datetime import datetime, timezone
from typing import List

from app.config import get_settings
from app.database import get_conn
from app.models.document import DocumentOut
from app.services import embedding_client, vector_store
from app.services.file_extractor import FileExtractError, extract_text

log = logging.getLogger(__name__)


class DocumentError(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_doc(row) -> DocumentOut:
    return DocumentOut(
        id=row["id"],
        agent_id=row["agent_id"],
        filename=row["filename"],
        file_type=row["file_type"],
        file_size=row["file_size"],
        char_count=row["char_count"],
        chunk_count=row["chunk_count"],
        status=row["status"],
        error=row["error"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def _chunk_text(text: str, size: int, overlap: int, min_size: int) -> List[str]:
    """Sliding-window chunker on word boundaries."""
    if size <= 0:
        raise DocumentError("CHUNK_SIZE must be positive.")
    if overlap < 0 or overlap >= size:
        overlap = min(max(overlap, 0), size // 4)

    words = text.split()
    if not words:
        return []

    chunks: List[str] = []
    step = max(1, size - overlap)
    # We operate on characters, but break on word boundaries near `size`
    i = 0
    while i < len(text):
        end = min(i + size, len(text))
        if end < len(text):
            # shift `end` to next whitespace within +100 chars to avoid mid-word
            boundary = text.find(" ", end)
            if boundary != -1 and boundary - end < 100:
                end = boundary
        chunk = text[i:end].strip()
        if len(chunk) >= min_size:
            chunks.append(chunk)
        if end >= len(text):
            break
        i += step
    return chunks


async def _embed_chunks(chunks: List[str]) -> List[bytes | None]:
    """
    Embed chunks in batches. Returns list of packed blobs (or None per chunk).
    Never raises.
    """
    settings = get_settings()
    if not settings.embeddings_ready():
        return [None] * len(chunks)

    result: List[bytes | None] = [None] * len(chunks)
    batch_size = 16
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start:start + batch_size]
        try:
            vecs = await embedding_client.embed_texts(batch)
        except Exception as exc:
            log.warning("Batch embed failed: %s", exc)
            vecs = None
        if vecs:
            for off, vec in enumerate(vecs):
                if vec is not None:
                    result[start + off] = vector_store.pack(vec)
    return result


def list_documents(agent_id: str | None = None) -> List[DocumentOut]:
    with get_conn() as conn:
        if agent_id:
            rows = conn.execute(
                "SELECT * FROM documents WHERE agent_id = ? ORDER BY id DESC",
                (agent_id,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM documents ORDER BY id DESC").fetchall()
        return [_row_to_doc(r) for r in rows]


def get_document(doc_id: int) -> DocumentOut | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        return _row_to_doc(row) if row else None


async def process_upload(agent_id: str, filename: str, data: bytes) -> DocumentOut:
    """
    Full pipeline: extract → chunk → embed → save.
    Returns final DocumentOut with status 'ready' or 'error'.
    """
    settings = get_settings()
    if not agent_id:
        raise DocumentError("agent_id is required.")

    # Validate agent exists
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM agents WHERE id = ?", (agent_id,)).fetchone()
        if not row:
            raise DocumentError(f"Agent '{agent_id}' not found.")

    # Validate size
    if len(data) > settings.upload_max_mb * 1024 * 1024:
        raise DocumentError(
            f"File too large ({len(data)//1024//1024} MB). Max: {settings.upload_max_mb} MB."
        )

    file_type = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    now = _now()

    # Insert placeholder row
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO documents "
            "(agent_id, filename, file_type, file_size, status, created_at) "
            "VALUES (?, ?, ?, ?, 'processing', ?)",
            (agent_id, filename, file_type, len(data), now),
        )
        doc_id = cur.lastrowid

    # Extract text
    try:
        text = extract_text(filename, data)
    except FileExtractError as exc:
        _finalise(doc_id, "error", str(exc))
        raise DocumentError(str(exc)) from exc

    char_count = len(text)
    chunks = _chunk_text(
        text,
        size=settings.chunk_size,
        overlap=settings.chunk_overlap,
        min_size=settings.chunk_min_size,
    )
    if not chunks:
        _finalise(doc_id, "error", "No usable text chunks.", char_count=char_count)
        raise DocumentError("No usable text chunks (file may be too small or unreadable).")

    # Embed (may return all None if embeddings unavailable — chunk still saved)
    try:
        blobs = await _embed_chunks(chunks)
    except Exception as exc:
        log.warning("Embedding step failed (chunks saved without vectors): %s", exc)
        blobs = [None] * len(chunks)

    # Save all chunks
    model_used = settings.embedding_model if settings.embeddings_ready() else ""
    with get_conn() as conn:
        for idx, (chunk, blob) in enumerate(zip(chunks, blobs), start=1):
            conn.execute(
                "INSERT INTO knowledge "
                "(agent_id, doc_id, title, content, tags, embedding, embedding_model, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    agent_id,
                    doc_id,
                    f"{filename} — part {idx}",
                    chunk,
                    f"doc:{doc_id}",
                    blob,
                    model_used,
                    _now(),
                ),
            )

    _finalise(doc_id, "ready", "", char_count=char_count, chunk_count=len(chunks))

    with get_conn() as conn:
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        return _row_to_doc(row)


def delete_document(doc_id: int) -> None:
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            raise DocumentError(f"Document {doc_id} not found.")
        conn.execute("DELETE FROM knowledge WHERE doc_id = ?", (doc_id,))
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))


def _finalise(
    doc_id: int,
    status: str,
    error: str,
    char_count: int | None = None,
    chunk_count: int | None = None,
) -> None:
    fields = ["status = ?", "error = ?"]
    values = [status, error[:1000]]
    if char_count is not None:
        fields.append("char_count = ?")
        values.append(char_count)
    if chunk_count is not None:
        fields.append("chunk_count = ?")
        values.append(chunk_count)
    values.append(doc_id)
    with get_conn() as conn:
        conn.execute(f"UPDATE documents SET {', '.join(fields)} WHERE id = ?", values)
