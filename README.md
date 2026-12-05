# CortexIQ — Retrieval-Augmented Institutional Knowledge Assistant with Adaptive Semantic Caching

**CortexIQ** is a full-stack enterprise RAG (Retrieval-Augmented Generation) assistant designed to deliver grounded, citation-backed answers while eliminating redundant LLM inference latency and API costs through a custom **Two-Tier Locality-Sensitive Hashing (LSH) Semantic Cache** and **Recency-Frequency-Centrality (RFS)** eviction engine.

---

## Key Performance Highlights

| Metric | Result |
| :--- | :--- |
| **Direct Semantic Cache Hit Latency (Zone 1)** | **2.89 ms** mean (**6,579× faster** than cold RAG at 19,014.8 ms) |
| **Cache Precision & False Positive Rate ($\tau \ge 0.75$)** | **100.0% Precision** / **0.0% FPR** |
| **Zero-Token Guardrail Rejection (Zone 0)** | **~9.84 ms** steady-state (**0 LLM tokens consumed**) |
| **Hybrid Retrieval Accuracy (`ChromaDB + BM25 + RRF k=60`)** | **0.967 MRR@5** / **100.0% Recall@5** |
| **Zipfian Cache Eviction (`RFS`)** | **74.4% hit rate** at capacity $N=20$ (vs. 69.0% LRU, 64.0% FIFO) |
| **Projected API Cost Reduction (at 75% Hit Rate)** | **75.0% cost & token savings** across 100k queries |

---

## System Architecture

CortexIQ uses a **Three-Zone Latency Execution Model** backed by a decoupled React 18 + FastAPI stack:

```text
User Query
   │
   ▼
[all-MiniLM-L6-v2 CPU Embedder (384-D)]
   │
   ▼
[LSH Semantic Cache Lookup (30 bands × 2 rows)]
   ├── sim >= 0.75  ──► Zone 1: Direct Cache Hit (2.89 ms, 0 LLM tokens)
   ├── 0.58–0.75    ──► Zone 2: Speculative Micro-LLM Verification (18.09 ms)
   └── sim < 0.58   ──► Hybrid Search (ChromaDB HNSW + Rank-BM25 + RRF k=60)
                           ├── max_rel < 0.32 ──► Zone 0: Guardrail Reject (~9.8 ms, 0 tokens)
                           └── max_rel >= 0.32 ─► Zone 3: Groq LLM Synthesis + Citations + Cache Store
```

### Core Engineering Features
* **Multi-Probe LSH Semantic Cache (`backend/app/services/cache_engine.py`):** Partitions 384-D normalized embeddings across 60 random hyperplanes (`b=30, r=2`) for sub-linear candidate lookup, paired with dual similarity thresholds (`0.75` direct / `0.58` candidate).
* **RFS Cache Eviction:** Evaluates $S_{\text{RFS}}(e) = 0.35 R(e) + 0.35 F(e) + 0.30 C_{\text{semantic}}(e)$ to preserve high-centrality topic hubs under Zipfian query workloads.
* **Atomic Document-Tag Cache Invalidation:** Deleting or updating a source document automatically removes ChromaDB chunks, re-syncs `BM25Okapi`, and purges all cached answers tagged with that `doc_id`.
* **Hybrid Dense-Sparse Retrieval (`backend/app/services/vector_store.py`):** Combines semantic vector search (`ChromaDB`) with exact lexical matching (`Rank-BM25`) via Reciprocal Rank Fusion (`k=60`).
* **Zero-Token Institutional Guardrail (`backend/app/services/rag_pipeline.py`):** Short-circuits out-of-scope queries locally before engaging the external LLM.
* **Strict Role-Based Access Control (RBAC):** `bcrypt` password hashing + HS256 JWTs isolating Student/Faculty Chat (`/chat`) from the Admin Dashboard (`/admin/*`).
* **Real-Time Telemetry & Voice Accessibility (`frontend/src/pages/`):** Recharts analytics (`AreaChart`, `BarChart`), live Semantic Cache Inspector (RFS scores, hit counts, `doc_ids`), expandable source citations, and browser-native `Web Speech API` TTS.

---

## Tech Stack

* **Backend:** Python 3.13, FastAPI, Uvicorn, SQLAlchemy (Async) + SQLite (`aiosqlite`), LangChain (`langchain-groq`), Pydantic v2, `passlib[bcrypt]`, `python-jose`
* **AI & Retrieval:** `sentence-transformers` (`all-MiniLM-L6-v2`), ChromaDB, `rank-bm25`, NumPy, Groq Cloud LPU
* **Frontend:** React 18, TypeScript, Vite 6, Tailwind CSS, Recharts, Axios, Lucide Icons, Web Speech API

---

## Project Structure

```text
CortexIQ/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routes: auth, chat, admin, analytics, ingest
│   │   ├── core/           # Config (.env), async SQLite database, bcrypt/JWT security
│   │   ├── models/         # SQLAlchemy ORM models (User, Conversation, Message, Document, AnalyticsEvent)
│   │   ├── services/       # LSH CacheEngine, Hybrid VectorStore, RAG Pipeline, Ingestion
│   │   └── main.py         # Application entrypoint & lifespan initialization
│   ├── .env.example        # Environment configuration template
│   └── requirements.txt    # Python dependencies
├── frontend/
│   ├── src/
│   │   ├── api/            # Axios client & typed API wrappers
│   │   ├── hooks/          # Authentication hook (useAuth)
│   │   ├── pages/          # LoginPage, ChatPage, AdminPage
│   │   └── App.tsx         # RBAC router
│   └── package.json
├── data/
│   └── sample_docs/        # Sample institutional policy text
└── start_windows.bat       # One-click local Windows launcher
```

---

## Quickstart (Local Setup)

### 1. Backend Setup
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Add your GROQ_API_KEY in backend/.env (free key at https://console.groq.com/keys)
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```

* **Web App:** `http://localhost:3000`
* **API Docs (Swagger):** `http://localhost:8000/docs`
* **Windows One-Click Launch:** Run `start_windows.bat` from the repository root after setting up `.venv`, `node_modules`, and `backend/.env`.
