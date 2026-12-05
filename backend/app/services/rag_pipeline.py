"""
RAG Pipeline — LangChain orchestration with Groq (free LLM).
This version validates the Groq key on startup, raises clearly if missing,
and never returns raw chunks as a "response".
"""

import os
import time
import asyncio
from typing import Optional
from dataclasses import dataclass, field

from app.core.config import settings
from app.services.embedder import embed_text
from app.services.vector_store import query_similar


@dataclass
class RAGResponse:
    answer: str
    citations: list = field(default_factory=list)
    confidence: float = 0.0
    latency_ms: float = 0.0
    tokens_used: int = 0
    from_cache: bool = False
    error: bool = False  # True means do NOT cache this response
    out_of_scope: bool = False  # True means out-of-scope query rejected by guardrails


SYSTEM_PROMPT = """You are CortexIQ, an institutional knowledge assistant for MIT World Peace University (MIT-WPU).

Your job is to answer questions from students and faculty about:
- Academic policies (attendance, grading, promotions)
- Examination rules (internal assessment, end-semester, supplementary)
- Administrative procedures (leave, library, scholarships, fee structure)
- Code of conduct and campus rules

STRICT RULES:
1. Answer ONLY from the provided context. Do not use any outside knowledge.
2. If the context does not contain enough information to answer, say: "I don't have information about that in the current knowledge base. Please contact the administration directly."
3. If the user query is outside the scope of MIT-WPU (e.g. general coding, entertainment, sports, cooking, unrelated trivia), politely decline and state that you only handle MIT-WPU institutional queries.
4. Be concise and direct. Answer the actual question asked — do not dump the entire document.
5. Always cite the source document name at the end of your answer.
6. Do not repeat the question back. Just answer it.
7. End with a one-line confidence statement: Confidence: High / Medium / Low — based on how well the context supports your answer.

Format: Plain prose. Use bullet points only when listing multiple distinct items. Keep answers under 200 words unless the question requires more detail."""


def _build_prompt(query: str, context_chunks: list[dict]) -> str:
    ctx_parts = []
    for i, c in enumerate(context_chunks):
        ctx_parts.append(f"[Source {i+1}: {c['source']}]\n{c['text']}")
    ctx_text = "\n\n---\n\n".join(ctx_parts)

    return f"""Use the following context from MIT-WPU institutional documents to answer the query.

CONTEXT:
{ctx_text}

QUERY: {query}

Answer the query based strictly on the context above. Be direct and concise."""


def _get_groq_client():
    """
    Returns a working Groq LangChain client.
    Raises ValueError with a clear message if the key is missing or invalid.
    """
    key = settings.GROQ_API_KEY
    if not key or key.strip() == "" or key == "gsk_your_key_here":
        raise ValueError(
            "GROQ_API_KEY is not set. Open backend/.env and add your key from https://console.groq.com/keys"
        )

    try:
        from langchain_groq import ChatGroq
        return ChatGroq(
            api_key=key.strip(),
            model_name=settings.GROQ_MODEL,
            temperature=0.1,
            max_tokens=1024,
            timeout=30,
        )
    except ImportError:
        raise ImportError("langchain_groq is not installed. Run: pip install langchain-groq")


def _compute_confidence(distances: list[float]) -> float:
    if not distances:
        return 0.0
    # True cosine similarity = 1.0 - distance
    sims = [max(0.0, 1.0 - d) for d in distances]
    avg_sim = sum(sims) / len(sims)
    return round(max(0.0, min(1.0, avg_sim)), 3)


async def run_rag(query: str, history: Optional[list] = None) -> RAGResponse:
    t0 = time.time()

    # 1. Embed query (runs in thread pool — CPU bound)
    loop = asyncio.get_event_loop()
    q_vec = await loop.run_in_executor(None, embed_text, query)

    # 2. Retrieve top-k chunks from ChromaDB + BM25 Hybrid Search
    results = query_similar(q_vec.tolist(), query_text=query, n_results=5)
    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    # Guardrail Check: Calculate top cosine relevance score (1.0 - distance)
    # Chroma distance is 1 - cosine_similarity, so true similarity is 1.0 - d
    relevances = [round(1.0 - d, 3) for d in distances] if distances else []
    max_rel = max(relevances) if relevances else 0.0
    min_guardrail_rel = float(getattr(settings, "GUARDRAIL_MIN_RELEVANCE", 0.35))

    # If documents are missing or relevance is below guardrail threshold, cleanly reject
    if not docs or max_rel < min_guardrail_rel:
        print(f"[GUARDRAIL TRIGGERED] Query '{query[:50]}' max relevance {max_rel:.3f} < {min_guardrail_rel}")
        return RAGResponse(
            answer=(
                "I am CortexIQ, an institutional knowledge assistant for MIT World Peace University (MIT-WPU). "
                "I can only answer questions related to MIT-WPU academic programs, admissions, fees, scholarships, "
                "examinations, and campus policies. Your question appears to be outside this institutional scope."
            ),
            confidence=0.0,
            latency_ms=round((time.time() - t0) * 1000, 1),
            tokens_used=0,
            citations=[],
            error=False,
            out_of_scope=True,
        )

    # 3. Build context
    context_chunks = [
        {
            "text": docs[i],
            "source": metas[i].get("source", "Unknown document"),
            "doc_id": metas[i].get("document_id", ""),
            "chunk_index": metas[i].get("chunk_index", i),
        }
        for i in range(len(docs))
    ]

    confidence = _compute_confidence(distances)

    # 4. Call Groq LLM — raise if key is missing, never silently fall back
    try:
        llm = _get_groq_client()
    except (ValueError, ImportError) as e:
        # Return an error response that will NOT be cached
        return RAGResponse(
            answer=f"⚠️ LLM not configured: {str(e)}",
            confidence=0.0,
            latency_ms=round((time.time() - t0) * 1000, 1),
            error=True,  # NEVER cache this
        )

    try:
        from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

        prompt = _build_prompt(query, context_chunks)
        messages = [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=prompt)]

        # Add last 2 conversation turns for multi-turn context
        if history:
            history_messages = []
            for turn in history[-4:]:
                if turn.get("user"):
                    history_messages.append(HumanMessage(content=turn["user"]))
                if turn.get("assistant") and not turn["assistant"].startswith("⚠️"):
                    history_messages.append(AIMessage(content=turn["assistant"]))
            # Insert history before the current question
            messages = [messages[0]] + history_messages + [messages[1]]

        response = await loop.run_in_executor(None, lambda: llm.invoke(messages))
        answer = response.content

        # Extract token usage if available
        tokens_used = 0
        if hasattr(response, "usage_metadata") and response.usage_metadata:
            tokens_used = response.usage_metadata.get("total_tokens", 0)

    except Exception as e:
        error_msg = str(e)
        print(f"[ERROR] Groq API call failed: {error_msg}")

        # Specific error messages for common issues
        if "401" in error_msg or "invalid_api_key" in error_msg.lower():
            answer = "⚠️ Groq API key is invalid. Please check your key at https://console.groq.com/keys and update backend/.env"
        elif "429" in error_msg or "rate_limit" in error_msg.lower():
            answer = "⚠️ Groq rate limit reached. Please wait a moment and try again."
        elif "model" in error_msg.lower() and "not found" in error_msg.lower():
            answer = f"⚠️ Model '{settings.GROQ_MODEL}' not found. Update GROQ_MODEL in backend/.env to 'llama3-8b-8192'"
        else:
            answer = f"⚠️ LLM error: {error_msg}"

        return RAGResponse(
            answer=answer,
            confidence=0.0,
            latency_ms=round((time.time() - t0) * 1000, 1),
            error=True,  # NEVER cache error responses
        )

    # 5. Build citations
    citations = []
    for i, c in enumerate(context_chunks):
        if i >= len(distances):
            continue
        rel_score = round(1.0 - distances[i], 3)
        if rel_score > 0.30: # only include actually relevant ones
            citations.append({
                "source": c["source"],
                "doc_id": c.get("doc_id", ""),
                "chunk_index": c["chunk_index"],
                "relevance_score": rel_score,
                "text_preview": c["text"][:250] + "..." if len(c["text"]) > 250 else c["text"],
            })

    latency_ms = round((time.time() - t0) * 1000, 1)
    print(f"[OK] Groq RAG complete: {latency_ms}ms, {tokens_used} tokens, confidence={confidence}")

    return RAGResponse(
        answer=answer,
        citations=citations,
        confidence=confidence,
        latency_ms=latency_ms,
        tokens_used=tokens_used,
        error=False,
    )


async def verify_cached_candidate(candidate_response: str, query: str) -> Optional[str]:
    """
    Tier 2 Speculative Verification:
    Performs a fast, lightweight verification call to Groq checking whether
    the candidate cached answer directly and sufficiently answers the user's new query.
    Returns:
        - The refined/verified answer if sufficient.
        - None if INSUFFICIENT or if verification fails (triggering full RAG fallback).
    """
    try:
        from langchain_groq import ChatGroq
        from langchain_core.messages import SystemMessage, HumanMessage
        key = settings.GROQ_API_KEY
        if not key or key.strip() == "" or key == "gsk_your_key_here":
            return None

        verifier_llm = ChatGroq(
            api_key=key.strip(),
            model_name=settings.GROQ_MODEL,
            temperature=0.0,
            max_tokens=256,
            timeout=8,
        )

        verify_prompt = (
            f"You are a strict QA verification assistant for MIT World Peace University (MIT-WPU).\n"
            f"Given ONLY the following verified institutional information:\n"
            f'"""\n{candidate_response}\n"""\n\n'
            f"Can this information accurately and completely answer the following user question?\n"
            f'Question: "{query}"\n\n'
            f"If YES, answer the question directly and concisely based ONLY on the provided information.\n"
            f"If NO (missing details, ambiguous, or irrelevant), reply with ONLY the word 'INSUFFICIENT'."
        )

        messages = [
            SystemMessage(content="You are a strict factual QA verifier. If information is not explicitly present, answer INSUFFICIENT."),
            HumanMessage(content=verify_prompt)
        ]

        loop = asyncio.get_event_loop()
        resp = await loop.run_in_executor(None, lambda: verifier_llm.invoke(messages))
        content = (resp.content or "").strip()

        if content and not content.upper().startswith("INSUFFICIENT") and not content.startswith("⚠️"):
            return content
        return None
    except Exception as e:
        print(f"[WARN] Speculative cache verification failed: {e}")
        return None