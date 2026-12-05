"""
Document Ingestion API — upload PDF/DOCX/TXT, triggers async indexing pipeline.
"""

import os
import uuid
import asyncio
import shutil
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.config import settings
from app.models.document import Document
from app.services.ingestion import ingest_document

router = APIRouter()

ALLOWED_TYPES = {
    "application/pdf": "pdf",
    "text/plain": "txt",
    "text/markdown": "txt",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
}

os.makedirs(settings.DOCS_DIR, exist_ok=True)


async def _run_ingestion(file_path: str, doc_id: str, original_name: str, file_type: str):
    """Background task: run ingestion with a fresh DB session."""
    from app.core.database import AsyncSessionLocal
    async with AsyncSessionLocal() as db:
        await ingest_document(file_path, doc_id, original_name, file_type, db)


@router.post("/upload")
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    # Validate type
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    # Check extension and mime type
    ext = os.path.splitext(file.filename or "")[1].lower().lstrip(".")
    ext_map = {"pdf": "pdf", "txt": "txt", "docx": "docx", "md": "txt", "markdown": "txt"}

    file_type = ext_map.get(ext) or ALLOWED_TYPES.get(content_type)
    if not file_type:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {content_type or ext}. Allowed: PDF, TXT, DOCX, MD"
        )

    doc_id = str(uuid.uuid4())
    saved_name = f"{doc_id}.{file_type}"
    file_path = os.path.join(settings.DOCS_DIR, saved_name)

    # Save file
    with open(file_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    # Create DB record
    doc = Document(
        id=doc_id,
        filename=saved_name,
        original_name=file.filename or saved_name,
        file_type=file_type,
        status="pending",
    )
    db.add(doc)
    await db.commit()

    # Kick off background ingestion
    background_tasks.add_task(_run_ingestion, file_path, doc_id, file.filename or saved_name, file_type)

    return {
        "status": "queued",
        "document_id": doc_id,
        "original_name": file.filename,
        "message": "Document upload queued for indexing. Check /api/admin/documents for status.",
    }


@router.get("/status/{doc_id}")
async def ingestion_status(doc_id: str, db: AsyncSession = Depends(get_db)):
    from sqlalchemy import select
    result = await db.execute(select(Document).where(Document.id == doc_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return {
        "id": doc.id,
        "status": doc.status,
        "chunk_count": doc.chunk_count,
        "error_msg": doc.error_msg,
    }