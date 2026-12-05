"""
Admin API
- Reset statistics (wipes analytics_events, optionally cache)
- View all conversations with metadata (no message content)
- Clear any user's conversation history
- Document management, cache inspection, user management
"""

from fastapi import APIRouter, Depends, Request, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, delete
from sqlalchemy import update

from app.core.database import get_db
from app.models.document import Document
from app.models.user import User
from app.models.conversation import Conversation, Message
from app.models.analytics_event import AnalyticsEvent
from app.services.vector_store import (
    collection_count,
    clear_collection,
)
router = APIRouter()


# ── Documents ──────────────────────────────────────────────────────────────

@router.get("/documents")
async def list_documents(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Document).order_by(Document.created_at.desc()))
    docs = result.scalars().all()
    return [
        {
            "id": d.id, "original_name": d.original_name, "file_type": d.file_type,
            "chunk_count": d.chunk_count, "status": d.status, "error_msg": d.error_msg,
            "created_at": d.created_at.isoformat() if d.created_at else None,
            "indexed_at": d.indexed_at.isoformat() if d.indexed_at else None,
        }
        for d in docs
    ]


@router.delete("/documents/{doc_id}")
async def delete_document(doc_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Document).where(Document.id == doc_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(404, "Document not found")
    from app.services.vector_store import delete_by_document_id
    delete_by_document_id(doc_id)
    # Document-aware cache invalidation: purge all cache entries citing this document
    purged_cache_entries = _get_cache_engine(request).invalidate_by_document_id(doc_id)
    await db.delete(doc)
    await db.commit()
    return {"status": "deleted", "id": doc_id, "purged_cache_entries": purged_cache_entries}


# ── Cache ──────────────────────────────────────────────────────────────────

def _get_cache_engine(request: Request):
    engine = getattr(request.app.state, "cache_engine", None)
    if engine is None:
        from app.services.cache_engine import SemanticCacheEngine
        engine = SemanticCacheEngine()
        request.app.state.cache_engine = engine
    return engine


@router.get("/cache/entries")
async def get_cache_entries(request: Request):
    engine = _get_cache_engine(request)
    return {"stats": engine.stats(), "entries": engine.get_all_entries()}


@router.delete("/cache/entries/{entry_id}")
async def delete_cache_entry(entry_id: str, request: Request):
    engine = _get_cache_engine(request)
    deleted = engine.remove_entry(entry_id)
    if not deleted:
        raise HTTPException(404, "Cache entry not found")
    return {"status": "deleted", "id": entry_id}


@router.delete("/cache/clear")
async def clear_cache(request: Request):
    engine = _get_cache_engine(request)
    engine.clear_all()
    return {"status": "cache cleared"}


# ── Statistics / Analytics ─────────────────────────────────────────────────

@router.delete("/statistics/reset")
async def reset_statistics(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Reset statistics and cache without wiping indexed knowledge documents.
    Clears analytics events and the in-memory semantic cache.
    Documents and their vector embeddings are preserved.
    """
    # 1. Clear analytics events
    await db.execute(delete(AnalyticsEvent))
    await db.commit()

    # 2. Clear semantic cache
    _get_cache_engine(request).clear_all()

    return {
        "status": "reset",
        "message": "Analytics statistics and semantic cache reset successfully.",
    }


# ── Conversations (admin sees metadata only, no message content) ───────────

@router.get("/conversations")
async def admin_list_conversations(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Conversation).order_by(Conversation.created_at.desc()).limit(200)
    )
    convos = result.scalars().all()
    out = []
    for c in convos:
        msg_count_q = await db.execute(
            select(func.count(Message.id)).where(Message.conversation_id == c.id)
        )
        msg_count = msg_count_q.scalar() or 0
        # Get user info
        username = "anonymous"
        if c.user_id and c.user_id != "admin":
            u_result = await db.execute(select(User).where(User.id == c.user_id))
            u = u_result.scalar_one_or_none()
            if u:
                username = u.username

        out.append({
            "id": c.id,
            "user_id": c.user_id,
            "username": username,
            "message_count": msg_count,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        })
    return out


@router.delete("/conversations/{conv_id}")
async def admin_delete_conversation(conv_id: str, db: AsyncSession = Depends(get_db)):
    await db.execute(delete(Message).where(Message.conversation_id == conv_id))
    result = await db.execute(select(Conversation).where(Conversation.id == conv_id))
    conv = result.scalar_one_or_none()
    if conv:
        await db.delete(conv)
    await db.commit()
    return {"status": "deleted"}


@router.delete("/conversations/user/{user_id}")
async def admin_clear_user_history(user_id: str, db: AsyncSession = Depends(get_db)):
    """Clear all conversations for a specific user."""
    result = await db.execute(
        select(Conversation).where(Conversation.user_id == user_id)
    )
    convos = result.scalars().all()
    for c in convos:
        await db.execute(delete(Message).where(Message.conversation_id == c.id))
        await db.delete(c)
    await db.commit()
    return {"status": "cleared", "conversations_deleted": len(convos)}


# ── System stats ───────────────────────────────────────────────────────────

@router.get("/system/stats")
async def system_stats(request: Request, db: AsyncSession = Depends(get_db)):
    user_count = (await db.execute(select(func.count(User.id)))).scalar() or 0
    doc_count = (await db.execute(select(func.count(Document.id)))).scalar() or 0
    indexed_count = (await db.execute(
        select(func.count(Document.id)).where(Document.status == "indexed")
    )).scalar() or 0
    conv_count = (await db.execute(select(func.count(Conversation.id)))).scalar() or 0
    msg_count = (await db.execute(select(func.count(Message.id)))).scalar() or 0

    return {
        "users": user_count,
        "documents": doc_count,
        "indexed_documents": indexed_count,
        "vector_chunks": collection_count(),
        "conversations": conv_count,
        "messages": msg_count,
        "cache": _get_cache_engine(request).stats(),
    }


# ── Users ──────────────────────────────────────────────────────────────────

@router.get("/users")
async def list_users(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).order_by(User.created_at.desc()))
    users = result.scalars().all()
    return [
        {
            "id": u.id, "username": u.username, "email": u.email,
            "role": u.role.value, "is_active": u.is_active,
            "created_at": u.created_at.isoformat() if u.created_at else None,
        }
        for u in users
    ]


@router.patch("/users/{user_id}/toggle")
async def toggle_user(user_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(404, "User not found")
    user.is_active = not user.is_active
    await db.commit()
    return {"id": user_id, "is_active": user.is_active}