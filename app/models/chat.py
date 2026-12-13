"""Chat schemas."""
from datetime import datetime
from typing import Any, Dict, List
from pydantic import BaseModel, Field

class ChatRequest(BaseModel):
    agent_id: str = Field(..., min_length=2, max_length=64)
    session_id: str | None = Field(default=None, max_length=64)
    message: str = Field(..., min_length=1, max_length=4000)
    use_multi_agent: bool = Field(default=False, description="Set true to use 3-AI debate mode")

class MessageOut(BaseModel):
    role: str
    content: str
    created_at: datetime | None = None

class ChatResponse(BaseModel):
    session_id: str
    agent_id: str
    reply: str
    history: List[MessageOut]
    extracted_slots: Dict[str, Any] = Field(default_factory=dict)
    needs_human: bool = False
    record_id: int | None = None
    webhook_status: Dict[str, List[str]] = Field(default_factory=dict)
    # New fields for multi-agent
    multi_agent_steps: List[str] | None = None 
