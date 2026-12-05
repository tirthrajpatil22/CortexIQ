from sqlalchemy import Column, String, Float, Integer, DateTime, Text, JSON
from sqlalchemy.sql import func
from app.core.database import Base
import uuid


class CacheEntry(Base):
    __tablename__ = "cache_entries"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    query_text = Column(Text, nullable=False)
    query_embedding_key = Column(String, nullable=False)  # hash of embedding
    response_text = Column(Text, nullable=False)
    citations = Column(JSON, nullable=True)
    confidence = Column(Float, nullable=True)

    # Eviction policy fields (Recency + Frequency + Semantic Centrality)
    frequency = Column(Integer, default=1)
    semantic_centrality = Column(Float, default=0.5)
    last_accessed = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Computed eviction score: high = keep, low = evict
    eviction_score = Column(Float, default=0.5)