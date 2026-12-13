"""Document schemas."""
from datetime import datetime

from pydantic import BaseModel


class DocumentOut(BaseModel):
    id: int
    agent_id: str
    filename: str
    file_type: str
    file_size: int
    char_count: int
    chunk_count: int
    status: str
    error: str
    created_at: datetime
