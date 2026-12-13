"""Knowledge base endpoints."""
import logging
from typing import List

from fastapi import APIRouter, HTTPException

from app.models.knowledge import KnowledgeCreate, KnowledgeOut
from app.services import knowledge_service

log = logging.getLogger(__name__)
router = APIRouter(prefix="/knowledge", tags=["knowledge"])

@router.post("", response_model=KnowledgeOut, status_code=201)
def add_knowledge(payload: KnowledgeCreate):
    try:
        return knowledge_service.add_knowledge(payload)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

@router.get("", response_model=List[KnowledgeOut])
def list_knowledge(agent_id: str | None = None):
    return knowledge_service.list_knowledge(agent_id)

@router.delete("/{k_id}", status_code=204)
def delete_knowledge(k_id: int):
    try:
        knowledge_service.delete_knowledge(k_id)
    except knowledge_service.KnowledgeError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
