"""
Embedding Service — uses sentence-transformers (100% local, zero cost).
Model: all-MiniLM-L6-v2 (~80MB download, 384-dim, very fast on CPU).
"""

import numpy as np
from functools import lru_cache
from app.core.config import settings

_model = None


def get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        print(f"[INFO] Loading embedding model: {settings.EMBEDDING_MODEL}")
        _model = SentenceTransformer(settings.EMBEDDING_MODEL)
        print(f"[OK] Embedding model loaded")
    return _model


def embed_text(text: str) -> np.ndarray:
    model = get_model()
    vec = model.encode(text, normalize_embeddings=True)
    return vec.astype(np.float32)


def embed_batch(texts: list[str]) -> list[np.ndarray]:
    model = get_model()
    vecs = model.encode(texts, normalize_embeddings=True, batch_size=32, show_progress_bar=False)
    return [v.astype(np.float32) for v in vecs]