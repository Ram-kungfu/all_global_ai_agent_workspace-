"""Chat endpoints."""
import logging
from typing import List

from fastapi import APIRouter, HTTPException
from app.models.chat import ChatRequest, ChatResponse, MessageOut
from app.services import chat_service

log = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])

@router.post("", response_model=ChatResponse)
async def chat(payload: ChatRequest):
    try:
        result = await chat_service.handle_chat(
            agent_id=payload.agent_id,
            session_id=payload.session_id,
            user_message=payload.message,
            use_multi_agent=payload.use_multi_agent, # <--- NEW
        )
        return result
    except chat_service.ChatError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

@router.get("/sessions", response_model=List[dict])
def list_sessions(agent_id: str | None = None):
    return chat_service.list_sessions(agent_id)

@router.get("/history/{session_id}", response_model=List[MessageOut])
def get_history(session_id: str):
    return chat_service.get_session_history(session_id)
