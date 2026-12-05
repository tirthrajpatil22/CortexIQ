"""
Document Ingestion & Chunking Pipeline
Supports: PDF, TXT, DOCX
Chunks → Embeds → Indexes into ChromaDB
"""

import os
import uuid
import asyncio
from pathlib import Path
from typing import List, Dict

from app.core.config import settings
from app.services.embedder import embed_batch
from app.services.vector_store import add_chunks, delete_by_document_id


def extract_text_from_pdf(path: str) -> str:
    import pypdf
    reader = pypdf.PdfReader(path)
    return "\n\n".join(p.extract_text() or "" for p in reader.pages)


def extract_text_from_docx(path: str) -> str:
    from docx import Document
    doc = Document(path)
    return "\n\n".join(p.text for p in doc.paragraphs if p.text.strip())


def extract_text_from_txt(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def extract_text(path: str, file_type: str) -> str:
    if file_type == "pdf":
        return extract_text_from_pdf(path)
    elif file_type == "docx":
        return extract_text_from_docx(path)
    elif file_type in ("txt", "md"):
        return extract_text_from_txt(path)
    raise ValueError(f"Unsupported file type: {file_type}")


def chunk_text(text: str, chunk_size: int = None, overlap: int = None) -> List[str]:
    """Sliding-window word-level chunking."""
    chunk_size = chunk_size or settings.CHUNK_SIZE
    overlap = overlap or settings.CHUNK_OVERLAP
    words = text.split()
    chunks = []
    i = 0
    while i < len(words):
        chunk = " ".join(words[i: i + chunk_size])
        if chunk.strip():
            chunks.append(chunk)
        i += chunk_size - overlap
    return chunks


async def ingest_document(
    file_path: str,
    doc_id: str,
    original_name: str,
    file_type: str,
    db_session,
) -> int:
    """
    Full pipeline: extract → chunk → embed → store in ChromaDB.
    Returns number of chunks indexed.
    """
    from app.models.document import Document
    from sqlalchemy import select

    # Update status: processing
    result = await db_session.execute(select(Document).where(Document.id == doc_id))
    doc = result.scalar_one_or_none()
    if doc:
        doc.status = "processing"
        await db_session.commit()

    try:
        # 1. Extract text
        raw_text = extract_text(file_path, file_type)
        if not raw_text.strip():
            raise ValueError("Document appears to be empty or unreadable.")

        # 2. Chunk
        chunks = chunk_text(raw_text)
        if not chunks:
            raise ValueError("No chunks produced from document.")

        # 3. Embed (batch)
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = asyncio.get_event_loop()
        embeddings = await loop.run_in_executor(None, embed_batch, chunks)

        # 4. Build metadata
        metadatas = [
            {
                "document_id": doc_id,
                "source": original_name,
                "chunk_index": i,
                "file_type": file_type,
            }
            for i in range(len(chunks))
        ]
        chunk_ids = [f"{doc_id}_{i}" for i in range(len(chunks))]

        # 5. Remove old chunks if re-indexing
        delete_by_document_id(doc_id)

        # 6. Store in ChromaDB
        add_chunks(
            chunks=chunks,
            embeddings=[e.tolist() for e in embeddings],
            metadatas=metadatas,
            ids=chunk_ids,
        )

        # 7. Update DB record
        if doc:
            from datetime import datetime
            doc.status = "indexed"
            doc.chunk_count = len(chunks)
            doc.indexed_at = datetime.utcnow()
            await db_session.commit()

        return len(chunks)

    except Exception as e:
        if doc:
            doc.status = "failed"
            doc.error_msg = str(e)
            await db_session.commit()
        raise