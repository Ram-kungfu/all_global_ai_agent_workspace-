"""Knowledge base schemas."""
from datetime import datetime
from typing import List
from pydantic import BaseModel, Field

class KnowledgeCreate(BaseModel):
    agent_id: str = Field(..., min_length=2, max_length=64)
    title: str = Field(default="", max_length=200)
    content: str = Field(..., min_length=5, max_length=20000)
    tags: List[str] = Field(default_factory=list)

class KnowledgeOut(BaseModel):
    id: int
    agent_id: str
    title: str
    content: str
    tags: List[str]
    created_at: datetime
