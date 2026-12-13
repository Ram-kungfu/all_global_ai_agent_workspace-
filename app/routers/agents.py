"""Agent management endpoints."""
import logging
from typing import List

from fastapi import APIRouter, HTTPException, status

from app.models.agent import AgentCreate, AgentOut, AgentUpdate
from app.services import agent_service

log = logging.getLogger(__name__)
router = APIRouter(prefix="/agents", tags=["agents"])

@router.post("", response_model=AgentOut, status_code=status.HTTP_201_CREATED)
def create_agent(payload: AgentCreate):
    try:
        return agent_service.create_agent(payload)
    except agent_service.AgentError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

@router.get("", response_model=List[AgentOut])
def list_agents():
    return agent_service.list_agents()

@router.get("/{agent_id}", response_model=AgentOut)
def get_agent(agent_id: str):
    agent = agent_service.get_agent(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found.")
    return agent

@router.patch("/{agent_id}", response_model=AgentOut)
def update_agent(agent_id: str, payload: AgentUpdate):
    try:
        return agent_service.update_agent(agent_id, payload)
    except agent_service.AgentError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_agent(agent_id: str):
    try:
        agent_service.delete_agent(agent_id)
    except agent_service.AgentError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
