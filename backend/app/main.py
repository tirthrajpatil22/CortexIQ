"""
CortexIQ — FastAPI Backend Entry Point
RAG + Adaptive Semantic Cache + Analytics
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.api import chat, admin, analytics, ingest, auth
from app.core.config import settings
from app.core.database import init_db
from app.services.vector_store import init_vector_store
from app.services.cache_engine import SemanticCacheEngine


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db()
    await init_vector_store()
    if not hasattr(app.state, "cache_engine") or app.state.cache_engine is None:
        app.state.cache_engine = SemanticCacheEngine()
    print("[OK] CortexIQ backend started")
    yield
    # Shutdown
    print("[INFO] CortexIQ backend shutting down")


app = FastAPI(
    title="CortexIQ API",
    description="RAG-based Institutional Knowledge Assistant with Adaptive Semantic Caching",
    version="1.0.0",
    lifespan=lifespan,
)

app.state.cache_engine = SemanticCacheEngine()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(chat.router, prefix="/api/chat", tags=["chat"])
app.include_router(admin.router, prefix="/api/admin", tags=["admin"])
app.include_router(analytics.router, prefix="/api/analytics", tags=["analytics"])
app.include_router(ingest.router, prefix="/api/ingest", tags=["ingest"])


@app.get("/")
async def root():
    return {"status": "ok", "service": "CortexIQ", "version": "1.0.0"}


@app.get("/health")
async def health():
    return {"status": "healthy"}