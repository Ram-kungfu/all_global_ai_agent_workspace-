"""Lead / intake record endpoints."""
import logging
from typing import List

from fastapi import APIRouter, HTTPException

from app.models.record import RecordCreate, RecordOut
from app.services import record_service

log = logging.getLogger(__name__)
router = APIRouter(prefix="/records", tags=["records"])

@router.post("", response_model=RecordOut, status_code=201)
def create_record(payload: RecordCreate):
    try:
        return record_service.create_record(payload)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

@router.get("", response_model=List[RecordOut])
def list_records(agent_id: str | None = None):
    return record_service.list_records(agent_id)
