from sqlalchemy import Column, String, Float, Boolean, DateTime
from sqlalchemy.sql import func
from app.core.database import Base
import uuid


class AnalyticsEvent(Base):
    __tablename__ = "analytics_events"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    event_type = Column(String, nullable=False)    # "cache_hit" | "cache_miss" | "rag_call"
    query_text = Column(String, nullable=True)
    latency_ms = Column(Float, nullable=True)
    cache_hit = Column(Boolean, default=False)
    similarity_score = Column(Float, nullable=True)
    tokens_used = Column(Float, nullable=True)
    estimated_cost_usd = Column(Float, nullable=True)
    user_id = Column(String, nullable=True)
    session_id = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())