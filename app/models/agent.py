"""Agent schemas."""
from datetime import datetime
from typing import Any, Dict, List
from pydantic import BaseModel, Field, field_validator

DEFAULT_SLOT_SCHEMA: Dict[str, str] = {
    "caller_name": "Full name of the caller if mentioned",
    "phone": "Phone number (10 digits) if mentioned",
    "address": "Address / city / locality if mentioned",
    "summary": "One-line summary of the user's request or problem",
    "needs_human": "true if user asks for a human, is angry, or the case is urgent",
}


class AgentCreate(BaseModel):
    id: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=120)
    purpose: str = Field(default="", max_length=300)
    system_prompt: str = Field(..., min_length=10, max_length=8000)
    languages: List[str] = Field(default_factory=lambda: ["Hindi", "English"])
    rules: List[str] = Field(default_factory=list)
    escalation: Dict[str, Any] = Field(default_factory=dict)
    custom_slots: Dict[str, str] = Field(default_factory=dict)
    use_rag: bool = True
    custom_llm_api_key: str = Field(default="", max_length=300)
    custom_elevenlabs_key: str = Field(default="", max_length=300)
    ivr_digit: str = Field(default="", max_length=2, description="1-9 or empty")

    @field_validator("id")
    @classmethod
    def validate_id(cls, v: str) -> str:
        v = v.strip().lower()
        if not all(c.isalnum() or c in "-_" for c in v):
            raise ValueError("id must contain only a-z, 0-9, - or _")
        return v

    @field_validator("languages")
    @classmethod
    def validate_langs(cls, v: List[str]) -> List[str]:
        cleaned = [x.strip() for x in v if x and x.strip()]
        if not cleaned:
            raise ValueError("At least one language required.")
        return cleaned

    @field_validator("custom_slots")
    @classmethod
    def validate_slots(cls, v: Dict[str, str]) -> Dict[str, str]:
        if not v:
            return {}
        if len(v) > 30:
            raise ValueError("Max 30 custom slots allowed.")
        for k, desc in v.items():
            if not k or not isinstance(k, str) or not k.replace("_", "").isalnum():
                raise ValueError(f"Invalid slot key: {k!r}")
            if not isinstance(desc, str) or len(desc) > 400:
                raise ValueError(f"Slot '{k}' description too long")
        v.setdefault(
            "needs_human",
            "true if user asks for a human, is angry, or the case is urgent",
        )
        return v


class AgentUpdate(BaseModel):
    name: str | None = None
    purpose: str | None = None
    system_prompt: str | None = None
    languages: List[str] | None = None
    rules: List[str] | None = None
    escalation: Dict[str, Any] | None = None
    custom_slots: Dict[str, str] | None = None
    use_rag: bool | None = None
    active: bool | None = None
    custom_llm_api_key: str | None = Field(default=None, max_length=300)
    custom_elevenlabs_key: str | None = Field(default=None, max_length=300)
    ivr_digit: str | None = None


class AgentOut(BaseModel):
    id: str
    name: str
    purpose: str
    system_prompt: str
    languages: List[str]
    rules: List[str]
    escalation: Dict[str, Any]
    custom_slots: Dict[str, str]
    use_rag: bool
    active: bool
    custom_llm_api_key: str
    custom_elevenlabs_key: str
    ivr_digit: str
    created_at: datetime
