"""Document upload / list / delete API."""
import logging
from typing import List

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.models.document import DocumentOut
from app.services import document_service

log = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])

MAX_READ = 50 * 1024 * 1024  # 50MB hard read cap (config also has UPLOAD_MAX_MB)


@router.post("", response_model=DocumentOut, status_code=201)
async def upload_document(
    agent_id: str = Form(...),
    file: UploadFile = File(...),
):
    try:
        data = await file.read(MAX_READ)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to read upload: {exc}")

    try:
        return await document_service.process_upload(
            agent_id=agent_id.strip(),
            filename=file.filename or "upload",
            data=data,
        )
    except document_service.DocumentError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        log.exception("Upload failed")
        raise HTTPException(status_code=500, detail=f"Upload failed: {exc}")


@router.get("", response_model=List[DocumentOut])
def list_documents(agent_id: str | None = None):
    return document_service.list_documents(agent_id)


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: int):
    doc = document_service.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document {doc_id} not found.")
    return doc


@router.delete("/{doc_id}", status_code=204)
def delete_document(doc_id: int):
    try:
        document_service.delete_document(doc_id)
    except document_service.DocumentError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
