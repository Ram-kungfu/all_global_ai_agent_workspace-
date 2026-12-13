"""OpenAI-compatible embeddings client. Returns None on any failure."""
import logging
from typing import List, Optional

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)


class EmbeddingError(Exception):
    pass


async def embed_texts(texts: List[str]) -> Optional[List[List[float]]]:
    settings = get_settings()
    if not settings.embeddings_ready():
        return None
    if not texts:
        return []

    url = f"{settings.embedding_base_url.rstrip('/')}/embeddings"
    headers = {
        "Authorization": f"Bearer {settings.embedding_api_key}",
        "Content-Type": "application/json",
    }
    body = {"model": settings.embedding_model, "input": texts}

    try:
        async with httpx.AsyncClient(timeout=settings.embedding_timeout) as client:
            resp = await client.post(url, headers=headers, json=body)
    except httpx.HTTPError as exc:
        log.warning("Embedding network error: %s", exc)
        return None

    if resp.status_code != 200:
        log.warning("Embedding API %s: %s", resp.status_code, resp.text[:200])
        return None

    try:
        data = resp.json()
        vectors = [item["embedding"] for item in data["data"]]
    except (KeyError, TypeError, ValueError) as exc:
        log.warning("Embedding malformed response: %s", exc)
        return None

    if vectors and len(vectors[0]) != settings.embedding_dim:
        log.warning("Embedding dim mismatch: got %d, configured %d.", len(vectors[0]), settings.embedding_dim)
    return vectors


async def embed_one(text: str) -> Optional[List[float]]:
    vecs = await embed_texts([text])
    if vecs is None or not vecs:
        return None
    return vecs[0]
