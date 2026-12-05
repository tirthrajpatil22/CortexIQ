"""
CortexIQ Configuration
Reads from backend/.env — make sure you're running uvicorn from inside the backend/ folder.
"""

import os
from pathlib import Path
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    # App
    APP_NAME: str = "CortexIQ"
    DEBUG: bool = True
    SECRET_KEY: str = "cortexiq-secret-key-change-in-production"

    # LLM — Groq (FREE). Get key at: https://console.groq.com/keys
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama3-8b-8192"

    # Embeddings — local sentence-transformers, zero cost
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    EMBEDDING_DIM: int = 384

    # Vector Store — ChromaDB local
    CHROMA_PERSIST_DIR: str = "./data/chroma_db"
    CHROMA_COLLECTION: str = "cortexiq_docs"

    # Semantic Cache & Guardrails
    CACHE_SIMILARITY_THRESHOLD: float = 0.70
    CACHE_DIRECT_THRESHOLD: float = 0.75
    CACHE_CANDIDATE_THRESHOLD: float = 0.58
    CACHE_MAX_ENTRIES: int = 500
    CACHE_LSH_BANDS: int = 30
    CACHE_LSH_ROWS: int = 2
    GUARDRAIL_MIN_RELEVANCE: float = 0.32

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./data/cortexiq.db"

    # JWT
    JWT_SECRET: str = "cortexiq-jwt-secret"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440

    # Document Ingestion
    CHUNK_SIZE: int = 400
    CHUNK_OVERLAP: int = 80
    DOCS_DIR: str = "./data/documents"

    # Admin
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "cortexiq123"

    class Config:
        # Look for .env in the current working directory (where uvicorn is run from)
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True
        extra = "ignore"


settings = Settings()

# Print key status on import so you can see immediately in the terminal
if settings.GROQ_API_KEY and settings.GROQ_API_KEY != "gsk_your_key_here":
    print(f"[OK] GROQ_API_KEY loaded (ends in ...{settings.GROQ_API_KEY[-6:]})")
else:
    print("[WARNING] GROQ_API_KEY is not set! Add it to backend/.env")
    print("   Get a free key at: https://console.groq.com/keys")