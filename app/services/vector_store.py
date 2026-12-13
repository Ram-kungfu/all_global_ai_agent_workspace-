"""Vector packing + cosine similarity using numpy."""
import logging
from typing import List, Optional, Tuple

import numpy as np

log = logging.getLogger(__name__)


def pack(vec: List[float]) -> bytes:
    return np.asarray(vec, dtype=np.float32).tobytes()


def unpack(blob: bytes) -> Optional[np.ndarray]:
    if blob is None:
        return None
    try:
        return np.frombuffer(blob, dtype=np.float32)
    except Exception as exc:
        log.warning("Vector unpack failed: %s", exc)
        return None


def cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    if a is None or b is None or a.shape != b.shape or a.size == 0:
        return 0.0
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def top_k(
    query_vec: np.ndarray,
    items: List[Tuple[int, Optional[np.ndarray]]],
    k: int,
    min_score: float = 0.20,
) -> List[Tuple[int, float]]:
    scored: List[Tuple[int, float]] = []
    for item_id, vec in items:
        if vec is None or vec.shape != query_vec.shape:
            continue
        s = cosine_sim(query_vec, vec)
        if s >= min_score:
            scored.append((item_id, s))
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:k]
