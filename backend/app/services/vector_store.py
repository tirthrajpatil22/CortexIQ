"""
Vector Store — ChromaDB + BM25 Hybrid Search (Dense + Sparse with RRF).
Stores chunked institutional documents for high-precision RAG retrieval.
"""

import os
import re
import chromadb
from chromadb.config import Settings as ChromaSettings
from typing import List, Dict, Optional
from rank_bm25 import BM25Okapi
from app.core.config import settings

_client = None
_collection = None
_bm25_model: Optional[BM25Okapi] = None
_bm25_ids: List[str] = []
_bm25_docs: List[str] = []
_bm25_metas: List[Dict] = []
_bm25_synced: bool = False


STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are",
    "as", "at", "be", "because", "been", "before", "being", "below", "between", "both", "but", "by",
    "can", "could", "did", "do", "does", "doing", "down", "during", "each", "few", "for", "from",
    "further", "had", "has", "have", "having", "he", "her", "here", "hers", "herself", "him", "himself",
    "his", "how", "i", "if", "in", "into", "is", "it", "its", "itself", "me", "more", "most", "my",
    "myself", "no", "nor", "not", "of", "off", "on", "once", "only", "or", "other", "our", "ours",
    "ourselves", "out", "over", "own", "same", "she", "should", "so", "some", "such", "than", "that",
    "the", "their", "theirs", "them", "themselves", "then", "there", "these", "they", "this", "those",
    "through", "to", "too", "under", "until", "up", "very", "was", "we", "were", "what", "when",
    "where", "which", "while", "who", "whom", "why", "with", "would", "you", "your", "yours", "yourself",
}


def _tokenize(text: str) -> List[str]:
    """Tokenize query and documents for BM25 matching, filtering common stopwords."""
    words = [w.lower() for w in re.findall(r'\b\w+\b', text) if len(w) > 1]
    filtered = [w for w in words if w not in STOPWORDS]
    return filtered if filtered else words


def sync_bm25():
    """Synchronize the in-memory BM25 index with current ChromaDB chunks."""
    global _bm25_model, _bm25_ids, _bm25_docs, _bm25_metas, _bm25_synced
    try:
        col = get_collection()
        data = col.get(include=["documents", "metadatas"])
        _bm25_ids = data.get("ids", []) or []
        _bm25_docs = data.get("documents", []) or []
        _bm25_metas = data.get("metadatas", []) or []
        if _bm25_docs and len(_bm25_docs) > 0:
            corpus = [_tokenize(d) for d in _bm25_docs]
            _bm25_model = BM25Okapi(corpus)
        else:
            _bm25_model = None
        _bm25_synced = True
    except Exception as e:
        print(f"[WARN] BM25 index sync failed: {e}")
        _bm25_model = None


def get_collection():
    global _client, _collection
    if _collection is None:
        os.makedirs(settings.CHROMA_PERSIST_DIR, exist_ok=True)
        _client = chromadb.PersistentClient(
            path=settings.CHROMA_PERSIST_DIR,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        _collection = _client.get_or_create_collection(
            name=settings.CHROMA_COLLECTION,
            metadata={"hnsw:space": "cosine"},
        )
    return _collection


async def init_vector_store():
    col = get_collection()
    count = col.count()
    sync_bm25()
    print(f"[OK] ChromaDB & BM25 Hybrid Store ready -- {count} chunks indexed")


def add_chunks(chunks: List[str], embeddings: List[List[float]],
               metadatas: List[Dict], ids: List[str]):
    col = get_collection()
    col.add(documents=chunks, embeddings=embeddings, metadatas=metadatas, ids=ids)
    sync_bm25()


def query_similar(
    query_embedding: List[float],
    query_text: str = "",
    n_results: int = 5,
) -> Dict:
    """
    Hybrid Search: Combines Dense Cosine Similarity (ChromaDB) with Sparse BM25 via Reciprocal Rank Fusion (RRF).
    """
    global _bm25_synced, _bm25_model
    col = get_collection()
    total_count = col.count()
    if total_count == 0:
        return {"documents": [[]], "metadatas": [[]], "distances": [[]]}

    # 1. Dense retrieval from ChromaDB
    dense_fetch_k = min(max(n_results * 2, 8), total_count)
    try:
        dense_results = col.query(
            query_embeddings=[query_embedding],
            n_results=dense_fetch_k,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as e:
        print(f"[WARN] Vector search query failed: {e}")
        dense_results = {"documents": [[]], "metadatas": [[]], "distances": [[]], "ids": [[]]}

    dense_docs = dense_results.get("documents", [[]])[0]
    dense_metas = dense_results.get("metadatas", [[]])[0]
    dense_dists = dense_results.get("distances", [[]])[0]
    dense_ids = dense_results.get("ids", [[]])[0] if "ids" in dense_results else []

    # Map dense candidates
    candidate_info = {}
    dense_ranks = {}
    for r, cid in enumerate(dense_ids):
        dense_ranks[cid] = r + 1
        candidate_info[cid] = {
            "document": dense_docs[r] if r < len(dense_docs) else "",
            "metadata": dense_metas[r] if r < len(dense_metas) else {},
            "distance": dense_dists[r] if r < len(dense_dists) else 0.5,
        }

    # 2. Sparse BM25 retrieval
    sparse_ranks = {}
    if query_text.strip():
        if not _bm25_synced or _bm25_model is None:
            sync_bm25()
        if _bm25_model and _bm25_ids:
            tokens = _tokenize(query_text)
            if tokens:
                bm25_scores = _bm25_model.get_scores(tokens)
                matched = [
                    (i, float(bm25_scores[i]))
                    for i in range(len(_bm25_ids))
                    if bm25_scores[i] > 0.0
                ]
                matched.sort(key=lambda x: x[1], reverse=True)
                for r, (idx, sc) in enumerate(matched[:dense_fetch_k]):
                    cid = _bm25_ids[idx]
                    sparse_ranks[cid] = r + 1
                    if cid not in candidate_info:
                        candidate_info[cid] = {
                            "document": _bm25_docs[idx],
                            "metadata": _bm25_metas[idx],
                            "distance": 0.88,  # Sparse-only match without dense support
                        }

    # If no BM25 matches or no query text, return dense results directly
    if not sparse_ranks:
        return {
            "documents": [dense_docs[:n_results]],
            "metadatas": [dense_metas[:n_results]],
            "distances": [dense_dists[:n_results]],
        }

    # 3. Reciprocal Rank Fusion (RRF)
    # Formula: RRF(d) = sum(1 / (60 + r))
    RRF_K = 60
    scored_candidates = []
    for cid, info in candidate_info.items():
        rrf_score = 0.0
        if cid in dense_ranks:
            rrf_score += 1.0 / (RRF_K + dense_ranks[cid])
        if cid in sparse_ranks:
            rrf_score += 1.0 / (RRF_K + sparse_ranks[cid])
        scored_candidates.append((cid, rrf_score, info))

    # Sort descending by RRF score
    scored_candidates.sort(key=lambda x: x[1], reverse=True)
    top_candidates = scored_candidates[:n_results]

    out_docs = [c[2]["document"] for c in top_candidates]
    out_metas = [c[2]["metadata"] for c in top_candidates]
    out_dists = [c[2]["distance"] for c in top_candidates]

    return {
        "documents": [out_docs],
        "metadatas": [out_metas],
        "distances": [out_dists],
    }


def delete_by_document_id(doc_id: str):
    col = get_collection()
    existing = col.get(where={"document_id": doc_id})
    if existing["ids"]:
        col.delete(ids=existing["ids"])
    sync_bm25()


def clear_collection() -> int:
    """
    Remove every vector/chunk from the current ChromaDB collection.

    Returns:
        Number of vectors removed.
    """
    col = get_collection()

    result = col.get()
    ids = result.get("ids", []) if result else []

    count = len(ids)

    if count > 0:
        col.delete(ids=ids)

    sync_bm25()
    print(f"[INFO] ChromaDB cleared -- {count} chunks removed")

    return count


def collection_count() -> int:
    return get_collection().count()
