"""Lead / intake record schemas."""
from datetime import datetime
from pydantic import BaseModel, Field

class RecordCreate(BaseModel):
    agent_id: str = Field(..., min_length=2, max_length=64)
    session_id: str | None = None
    caller_name: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=40)
    address: str = Field(default="", max_length=400)
    summary: str = Field(default="", max_length=2000)
    needs_human: bool = False

class RecordOut(BaseModel):
    id: int
    agent_id: str
    session_id: str | None
    caller_name: str
    phone: str
    address: str
    summary: str
    needs_human: bool
    created_at: datetime
