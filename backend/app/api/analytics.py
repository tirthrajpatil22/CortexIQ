"""
Analytics API — powers the admin dashboard charts.
Returns real data from the analytics_events table.
"""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from datetime import datetime, timedelta

from app.core.database import get_db
from app.models.analytics_event import AnalyticsEvent

router = APIRouter()


@router.get("/summary")
async def analytics_summary(request: Request, db: AsyncSession = Depends(get_db)):
    # Total counts
    total_q = await db.execute(select(func.count(AnalyticsEvent.id)))
    total_queries = total_q.scalar() or 0

    hits_q = await db.execute(
        select(func.count(AnalyticsEvent.id)).where(AnalyticsEvent.cache_hit == True)
    )
    total_hits = hits_q.scalar() or 0

    hit_rate = round(total_hits / total_queries * 100, 1) if total_queries else 0

    # Avg latency
    lat_q = await db.execute(select(func.avg(AnalyticsEvent.latency_ms)))
    avg_latency = round(lat_q.scalar() or 0, 1)

    # Latency for cache hits vs misses
    hit_lat_q = await db.execute(
        select(func.avg(AnalyticsEvent.latency_ms)).where(AnalyticsEvent.cache_hit == True)
    )
    miss_lat_q = await db.execute(
        select(func.avg(AnalyticsEvent.latency_ms)).where(AnalyticsEvent.cache_hit == False)
    )
    avg_hit_latency = round(hit_lat_q.scalar() or 0, 1)
    avg_miss_latency = round(miss_lat_q.scalar() or 0, 1)

    # Cost savings
    cost_q = await db.execute(select(func.sum(AnalyticsEvent.estimated_cost_usd)))
    total_cost = round(cost_q.scalar() or 0, 6)

    # Estimated saved cost (hits * avg cost per miss)
    miss_cost_q = await db.execute(
        select(func.avg(AnalyticsEvent.estimated_cost_usd)).where(AnalyticsEvent.cache_hit == False)
    )
    avg_miss_cost = miss_cost_q.scalar() or 0
    estimated_savings = round(total_hits * avg_miss_cost, 6)

    # Cache engine stats
    cache_stats = request.app.state.cache_engine.stats()

    return {
        "total_queries": total_queries,
        "total_cache_hits": total_hits,
        "direct_hits": total_hits,
        "assisted_hits": 0,
        "total_cache_misses": total_queries - total_hits,
        "cache_hit_rate_pct": hit_rate,
        "avg_latency_ms": avg_latency,
        "avg_hit_latency_ms": avg_hit_latency,
        "avg_miss_latency_ms": avg_miss_latency,
        "total_llm_cost_usd": total_cost,
        "estimated_savings_usd": estimated_savings,
        "cache_engine": cache_stats,
    }


@router.get("/timeseries")
async def analytics_timeseries(hours: int = 24, db: AsyncSession = Depends(get_db)):
    """Hourly hit/miss counts for the past N hours."""
    since = datetime.utcnow() - timedelta(hours=hours)
    result = await db.execute(
        select(AnalyticsEvent)
        .where(AnalyticsEvent.created_at >= since)
        .order_by(AnalyticsEvent.created_at)
    )
    events = result.scalars().all()

    # Bucket by hour
    buckets: dict = {}
    for e in events:
        hour_key = e.created_at.strftime("%Y-%m-%dT%H:00") if e.created_at else "unknown"
        if hour_key not in buckets:
            buckets[hour_key] = {"time": hour_key, "hits": 0, "misses": 0, "total": 0}
        if e.cache_hit:
            buckets[hour_key]["hits"] += 1
        else:
            buckets[hour_key]["misses"] += 1
        buckets[hour_key]["total"] += 1

    return sorted(buckets.values(), key=lambda x: x["time"])


@router.get("/latency-distribution")
async def latency_distribution(db: AsyncSession = Depends(get_db)):
    """Latency buckets for histogram."""
    result = await db.execute(
        select(AnalyticsEvent.latency_ms, AnalyticsEvent.cache_hit)
        .where(AnalyticsEvent.latency_ms.isnot(None))
    )
    rows = result.all()

    hit_latencies = [r.latency_ms for r in rows if r.cache_hit and r.latency_ms]
    miss_latencies = [r.latency_ms for r in rows if not r.cache_hit and r.latency_ms]

    return {
        "cache_hits": {
            "avg": round(sum(hit_latencies) / len(hit_latencies), 1) if hit_latencies else 0,
            "min": round(min(hit_latencies), 1) if hit_latencies else 0,
            "max": round(max(hit_latencies), 1) if hit_latencies else 0,
            "count": len(hit_latencies),
        },
        "cache_misses": {
            "avg": round(sum(miss_latencies) / len(miss_latencies), 1) if miss_latencies else 0,
            "min": round(min(miss_latencies), 1) if miss_latencies else 0,
            "max": round(max(miss_latencies), 1) if miss_latencies else 0,
            "count": len(miss_latencies),
        },
    }


@router.get("/recent-queries")
async def recent_queries(limit: int = 20, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(AnalyticsEvent)
        .order_by(AnalyticsEvent.created_at.desc())
        .limit(limit)
    )
    events = result.scalars().all()
    return [
        {
            "id": e.id,
            "query": e.query_text,
            "cache_hit": e.cache_hit,
            "event_type": e.event_type,
            "latency_ms": e.latency_ms,
            "similarity_score": e.similarity_score,
            "tokens_used": e.tokens_used,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        }
        for e in events
    ]