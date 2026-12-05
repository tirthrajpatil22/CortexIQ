"""
Chat API
- Conversations are user-scoped (each user sees only their own history)
- Citations filtered to relevance_score > 0.3 (only actually relevant chunks)
- Cache miss only calls RAG if no cache hit
"""

import uuid
import time
from fastapi import APIRouter, Depends, Request, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from pydantic import BaseModel
from typing import Optional, List
import asyncio

from app.core.database import get_db
from app.core.security import decode_token
from app.services.embedder import embed_text
from app.services.rag_pipeline import run_rag, verify_cached_candidate
from app.models.conversation import Message, Conversation
from app.models.analytics_event import AnalyticsEvent

router = APIRouter()


def _get_user_id(request: Request) -> Optional[str]:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    token = auth[7:]
    payload = decode_token(token)
    if not payload:
        return None
    return payload.get("sub")


class ChatRequest(BaseModel):
    query: str
    conversation_id: Optional[str] = None


class ChatResponse(BaseModel):
    answer: str
    citations: List[dict]
    confidence: float
    from_cache: bool
    cache_type: Optional[str] = None  # "direct", "assisted", or None
    similarity_score: float
    latency_ms: float
    conversation_id: str
    message_id: str
    error: bool = False


@router.post("/query", response_model=ChatResponse)
async def chat_query(req: ChatRequest, request: Request, db: AsyncSession = Depends(get_db)):
    t0 = time.time()
    user_id = _get_user_id(request)
    message_id = str(uuid.uuid4())

    if not req.query.strip():
        return ChatResponse(
            answer="Please enter a question.", citations=[], confidence=0.0,
            from_cache=False, similarity_score=0.0, latency_ms=0.0,
            conversation_id=req.conversation_id or "", message_id=message_id,
        )

    # Get or create conversation (user-scoped)
    conv_id = req.conversation_id
    if conv_id:
        result = await db.execute(select(Conversation).where(Conversation.id == conv_id))
        conv = result.scalar_one_or_none()
        # Security: don't allow accessing another user's conversation
        if conv and conv.user_id and conv.user_id != user_id and user_id != "admin":
            raise HTTPException(status_code=403, detail="Not your conversation")
        if not conv:
            conv_id = None

    if not conv_id:
        conv_id = str(uuid.uuid4())
        conv = Conversation(id=conv_id, session_id=conv_id, user_id=user_id)
        db.add(conv)
        await db.commit()

    # Save user message
    db.add(Message(
        id=str(uuid.uuid4()),
        conversation_id=conv_id,
        role="user",
        content=req.query,
        cache_hit=False,
        latency_ms=0,
    ))
    await db.commit()

    # Embed query
    loop = asyncio.get_event_loop()
    q_vec = await loop.run_in_executor(None, embed_text, req.query)

    # Semantic cache lookup
    cache_engine = getattr(request.app.state, "cache_engine", None)
    if cache_engine is None:
        from app.services.cache_engine import SemanticCacheEngine
        cache_engine = SemanticCacheEngine()
        request.app.state.cache_engine = cache_engine
    cache_result = cache_engine.lookup(q_vec)

    if cache_result.hit:
        latency_ms = round((time.time() - t0) * 1000, 1)
        db.add(AnalyticsEvent(
            event_type="cache_hit", query_text=req.query[:200],
            latency_ms=latency_ms, cache_hit=True,
            similarity_score=cache_result.similarity_score,
            tokens_used=0, estimated_cost_usd=0.0,
            session_id=conv_id, user_id=user_id,
        ))
        db.add(Message(
            id=message_id, conversation_id=conv_id, role="assistant",
            content=cache_result.response, citations=cache_result.citations,
            confidence=cache_result.confidence, cache_hit=True, latency_ms=latency_ms,
        ))
        await db.commit()
        return ChatResponse(
            answer=cache_result.response,
            citations=cache_result.citations or [],
            confidence=cache_result.confidence or 0.0,
            from_cache=True,
            cache_type="direct",
            similarity_score=cache_result.similarity_score,
            latency_ms=latency_ms,
            conversation_id=conv_id,
            message_id=message_id,
        )

    # 2. Tier 2: Speculative Micro-LLM Verification on Candidate Cached Answer
    if cache_result.tier == "candidate" and cache_result.candidate_response:
        verified_answer = await verify_cached_candidate(cache_result.candidate_response, req.query)
        if verified_answer:
            latency_ms = round((time.time() - t0) * 1000, 1)
            cache_engine.record_assisted_hit(cache_result.entry_id)
            # Store in cache under this query embedding with citation doc_ids so future exact queries hit directly
            cache_engine.store(
                entry_id=message_id,
                query_vec=q_vec,
                response=verified_answer,
                citations=cache_result.candidate_citations or [],
                confidence=cache_result.confidence or 0.85,
                query=req.query,
                doc_ids=cache_result.candidate_doc_ids or [],
            )
            db.add(AnalyticsEvent(
                event_type="cache_hit", query_text=req.query[:200],
                latency_ms=latency_ms, cache_hit=True,
                similarity_score=cache_result.similarity_score,
                tokens_used=60, estimated_cost_usd=0.0,
                session_id=conv_id, user_id=user_id,
            ))
            db.add(Message(
                id=message_id, conversation_id=conv_id, role="assistant",
                content=verified_answer, citations=cache_result.candidate_citations,
                confidence=cache_result.confidence or 0.85, cache_hit=True, latency_ms=latency_ms,
            ))
            await db.commit()
            print(f"[CACHE HIT (VERIFIED)] in {latency_ms}ms (sim={cache_result.similarity_score})")
            return ChatResponse(
                answer=verified_answer,
                citations=cache_result.candidate_citations or [],
                confidence=cache_result.confidence or 0.85,
                from_cache=True,
                cache_type="direct",
                similarity_score=cache_result.similarity_score,
                latency_ms=latency_ms,
                conversation_id=conv_id,
                message_id=message_id,
            )
        else:
            print(f"[INFO] Candidate verification indicated insufficient context; falling back to full RAG")

    # 3. Tier 3 / Verification fallback: Full RAG Pipeline
    # Cache miss — build history for multi-turn
    hist_result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conv_id)
        .where(Message.role.in_(["user", "assistant"]))
        .order_by(Message.created_at.asc())
        .limit(8)
    )
    hist_msgs = hist_result.scalars().all()
    history, tmp = [], None
    for m in hist_msgs:
        if m.role == "user":
            tmp = m.content
        elif m.role == "assistant" and tmp and not m.content.startswith("⚠️"):
            history.append({"user": tmp, "assistant": m.content})
            tmp = None

    # Run RAG
    rag_result = await run_rag(req.query, history=history)
    latency_ms = round((time.time() - t0) * 1000, 1)

    is_out_of_scope = getattr(rag_result, "out_of_scope", False)

    # Filter citations: only those with relevance_score > 0.30 (empty if out of scope)
    filtered_citations = [
        c for c in rag_result.citations
        if c.get("relevance_score", 0) > 0.30
    ] if rag_result.citations and not is_out_of_scope else []

    # Store in cache only if response is valid, not out of scope, and not an error
    if not rag_result.error and not is_out_of_scope and not rag_result.answer.startswith("⚠️"):
        doc_ids = list({c.get("doc_id") for c in filtered_citations if c.get("doc_id")})
        cache_engine.store(
            entry_id=message_id, query_vec=q_vec,
            response=rag_result.answer, citations=filtered_citations,
            confidence=rag_result.confidence,
            query=req.query,
            doc_ids=doc_ids,
        )

    event_type = "out_of_scope" if is_out_of_scope else ("error" if rag_result.error else "cache_miss")
    db.add(AnalyticsEvent(
        event_type=event_type,
        query_text=req.query[:200], latency_ms=latency_ms,
        cache_hit=False, similarity_score=cache_result.similarity_score,
        tokens_used=rag_result.tokens_used,
        estimated_cost_usd=rag_result.tokens_used * 0.0000002,
        session_id=conv_id, user_id=user_id,
    ))
    db.add(Message(
        id=message_id, conversation_id=conv_id, role="assistant",
        content=rag_result.answer, citations=filtered_citations,
        confidence=rag_result.confidence, cache_hit=False, latency_ms=latency_ms,
    ))
    await db.commit()

    return ChatResponse(
        answer=rag_result.answer, citations=filtered_citations,
        confidence=rag_result.confidence, from_cache=False,
        cache_type="guardrail" if is_out_of_scope else None,
        similarity_score=cache_result.similarity_score,
        latency_ms=latency_ms, conversation_id=conv_id,
        message_id=message_id, error=rag_result.error,
    )


@router.get("/conversations")
async def list_conversations(request: Request, db: AsyncSession = Depends(get_db)):
    user_id = _get_user_id(request)
    result = await db.execute(
        select(Conversation)
        .where(Conversation.user_id == user_id)
        .order_by(Conversation.created_at.desc())
        .limit(50)
    )
    convos = result.scalars().all()
    out = []
    for c in convos:
        first = await db.execute(
            select(Message)
            .where(Message.conversation_id == c.id, Message.role == "user")
            .order_by(Message.created_at.asc()).limit(1)
        )
        fm = first.scalar_one_or_none()
        title = (fm.content[:55] + "…") if fm and len(fm.content) > 55 else (fm.content if fm else "New conversation")
        out.append({"id": c.id, "title": title, "created_at": c.created_at.isoformat() if c.created_at else ""})
    return out


@router.post("/conversations/new")
async def new_conversation(request: Request, db: AsyncSession = Depends(get_db)):
    user_id = _get_user_id(request)
    conv_id = str(uuid.uuid4())
    db.add(Conversation(id=conv_id, session_id=conv_id, user_id=user_id))
    await db.commit()
    return {"conversation_id": conv_id}


@router.delete("/conversations/{conv_id}")
async def delete_conversation(conv_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    user_id = _get_user_id(request)
    result = await db.execute(select(Conversation).where(Conversation.id == conv_id))
    conv = result.scalar_one_or_none()
    if not conv:
        raise HTTPException(404, "Not found")
    if conv.user_id != user_id and user_id != "admin":
        raise HTTPException(403, "Not your conversation")
    await db.execute(delete(Message).where(Message.conversation_id == conv_id))
    await db.delete(conv)
    await db.commit()
    return {"status": "deleted"}


@router.get("/history/{conv_id}")
async def get_history(conv_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    user_id = _get_user_id(request)
    result = await db.execute(select(Conversation).where(Conversation.id == conv_id))
    conv = result.scalar_one_or_none()
    if conv and conv.user_id and conv.user_id != user_id and user_id != "admin":
        raise HTTPException(403, "Not your conversation")
    msgs = await db.execute(
        select(Message).where(Message.conversation_id == conv_id).order_by(Message.created_at.asc())
    )
    return [
        {
            "id": m.id, "role": m.role, "content": m.content,
            "citations": m.citations, "confidence": m.confidence,
            "cache_hit": m.cache_hit, "latency_ms": m.latency_ms,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in msgs.scalars().all()
    ]