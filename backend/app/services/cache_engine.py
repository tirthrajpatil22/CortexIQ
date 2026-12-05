"""
Adaptive Semantic Cache Engine
LSH-based lookup + RFS (Recency-Frequency-Semantic Centrality) eviction
Threshold lowered to 0.82 so paraphrased queries hit cache correctly
"""

import os
import json
import numpy as np
from typing import Optional, List
from dataclasses import dataclass
from datetime import datetime

from app.core.config import settings

CACHE_STORE_PATH = os.path.abspath(
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "cache_store.json")
)


@dataclass
class CacheResult:
    hit: bool
    response: Optional[str] = None
    citations: Optional[list] = None
    confidence: Optional[float] = None
    similarity_score: float = 0.0
    entry_id: Optional[str] = None
    tier: str = "miss"  # "direct_hit", "candidate", "miss"
    candidate_response: Optional[str] = None
    candidate_citations: Optional[list] = None
    candidate_doc_ids: Optional[list] = None


class LSHIndex:
    def __init__(self, dim: int, n_bands: int, n_rows: int):
        self.dim = dim
        self.n_bands = n_bands
        self.n_rows = n_rows
        np.random.seed(42)
        self.projections = np.random.randn(n_bands * n_rows, dim)
        self.buckets: dict = {}

    def _bits(self, vec: np.ndarray) -> List[int]:
        return ((self.projections @ vec) >= 0).astype(int).tolist()

    def _band_keys(self, bits: List[int]) -> List[tuple]:
        return [
            (b, tuple(bits[b * self.n_rows:(b + 1) * self.n_rows]))
            for b in range(self.n_bands)
        ]

    def add(self, entry_id: str, vec: np.ndarray):
        for key in self._band_keys(self._bits(vec)):
            bucket = self.buckets.setdefault(key, [])
            if entry_id not in bucket:
                bucket.append(entry_id)

    def remove(self, entry_id: str):
        for key in list(self.buckets.keys()):
            if entry_id in self.buckets[key]:
                self.buckets[key].remove(entry_id)

    def candidates(self, vec: np.ndarray) -> set:
        result = set()
        for key in self._band_keys(self._bits(vec)):
            result.update(self.buckets.get(key, []))
        return result


class SemanticCacheEngine:
    def __init__(self):
        self.lsh = LSHIndex(
            dim=settings.EMBEDDING_DIM,
            n_bands=settings.CACHE_LSH_BANDS,
            n_rows=settings.CACHE_LSH_ROWS,
        )
        self.entries: dict = {}
        self.max_entries = settings.CACHE_MAX_ENTRIES
        # Tiered thresholds:
        # Tier 1 (Direct Hit): similarity >= 0.75 -> instant cache return
        # Tier 2 (Candidate Speculative Verification): 0.58 <= similarity < 0.75 -> micro-LLM verify
        # Tier 3 (Miss): similarity < 0.58 -> direct to full RAG
        self.direct_threshold = float(getattr(settings, "CACHE_DIRECT_THRESHOLD", 0.75))
        self.candidate_threshold = float(getattr(settings, "CACHE_CANDIDATE_THRESHOLD", 0.58))
        self.threshold = self.direct_threshold
        self._hit_count = 0
        self._assisted_count = 0
        self._miss_count = 0
        self._load_from_disk()

    def _load_from_disk(self):
        try:
            if not os.path.exists(CACHE_STORE_PATH):
                return
            with open(CACHE_STORE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            loaded_entries = data.get("entries", {})
            for eid, item in loaded_entries.items():
                vec = np.array(item["vec"], dtype=np.float32)
                try:
                    dt = datetime.fromisoformat(item["last_accessed"]) if "last_accessed" in item else datetime.utcnow()
                except Exception:
                    dt = datetime.utcnow()
                self.entries[eid] = {
                    "query": item.get("query", ""),
                    "vec": vec,
                    "response": item.get("response", ""),
                    "citations": item.get("citations", []),
                    "confidence": item.get("confidence", 0.0),
                    "doc_ids": item.get("doc_ids", []),
                    "freq": item.get("freq", 1),
                    "last_accessed": dt,
                    "centrality": item.get("centrality", 0.5),
                }
                self.lsh.add(eid, vec)
            self._hit_count = data.get("hit_count", 0)
            self._assisted_count = data.get("assisted_count", 0)
            self._miss_count = data.get("miss_count", 0)
            print(f"[OK] Semantic cache loaded {len(self.entries)} entries from disk")
        except Exception as e:
            print(f"[WARN] Failed to load cache from disk: {e}")

    def _save_to_disk(self):
        try:
            os.makedirs(os.path.dirname(CACHE_STORE_PATH), exist_ok=True)
            serializable_entries = {}
            for eid, e in self.entries.items():
                serializable_entries[eid] = {
                    "query": e.get("query", ""),
                    "vec": e["vec"].tolist() if isinstance(e["vec"], np.ndarray) else list(e["vec"]),
                    "response": e.get("response", ""),
                    "citations": e.get("citations", []),
                    "confidence": e.get("confidence", 0.0),
                    "doc_ids": e.get("doc_ids", []),
                    "freq": e.get("freq", 1),
                    "last_accessed": e["last_accessed"].isoformat() if isinstance(e["last_accessed"], datetime) else str(e["last_accessed"]),
                    "centrality": e.get("centrality", 0.5),
                }
            payload = {
                "entries": serializable_entries,
                "hit_count": self._hit_count,
                "assisted_count": self._assisted_count,
                "miss_count": self._miss_count,
            }
            with open(CACHE_STORE_PATH, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[WARN] Failed to save cache to disk: {e}")

    def _cosine(self, a: np.ndarray, b: np.ndarray) -> float:
        denom = np.linalg.norm(a) * np.linalg.norm(b)
        return float(np.dot(a, b) / denom) if denom > 0 else 0.0

    def _rfs_score(self, e: dict) -> float:
        age_h = (datetime.utcnow() - e["last_accessed"]).total_seconds() / 3600
        R = np.exp(-0.693 * age_h)
        F = np.log1p(e["freq"]) / np.log1p(100)
        S = e["centrality"]
        return 0.35 * R + 0.35 * F + 0.30 * S

    def lookup(self, query_vec: np.ndarray) -> CacheResult:
        candidates = self.lsh.candidates(query_vec)
        best_sim, best_id = 0.0, None

        # Linear scan over all entries + LSH candidates ensures highest accuracy
        all_ids = set(self.entries.keys()) | candidates
        for cid in all_ids:
            if cid not in self.entries:
                continue
            sim = self._cosine(query_vec, self.entries[cid]["vec"])
            if sim > best_sim:
                best_sim = sim
                best_id = cid

        # Tier 1: Direct Cache Hit
        if best_id and best_sim >= self.direct_threshold:
            e = self.entries[best_id]
            e["freq"] += 1
            e["last_accessed"] = datetime.utcnow()
            self._hit_count += 1
            self._save_to_disk()
            print(f"[CACHE DIRECT HIT] sim={best_sim:.4f} id={best_id[:8]}")
            return CacheResult(
                hit=True,
                tier="direct_hit",
                response=e["response"],
                citations=e["citations"],
                confidence=e["confidence"],
                similarity_score=round(best_sim, 4),
                entry_id=best_id,
                candidate_doc_ids=e.get("doc_ids", []),
            )

        # Tier 2: Candidate for Speculative Micro-LLM Verification
        if best_id and best_sim >= self.candidate_threshold:
            e = self.entries[best_id]
            print(f"[CACHE CANDIDATE] (Tier 2) sim={best_sim:.4f} id={best_id[:8]}")
            return CacheResult(
                hit=False,
                tier="candidate",
                similarity_score=round(best_sim, 4),
                entry_id=best_id,
                candidate_response=e["response"],
                candidate_citations=e.get("citations"),
                confidence=e.get("confidence"),
                candidate_doc_ids=e.get("doc_ids", []),
            )

        # Tier 3: Cache Miss
        self._miss_count += 1
        self._save_to_disk()
        print(f"[CACHE MISS] sim={best_sim:.4f} (direct={self.direct_threshold}, candidate={self.candidate_threshold})")
        return CacheResult(hit=False, tier="miss", similarity_score=round(best_sim, 4))

    def record_assisted_hit(self, entry_id: Optional[str] = None):
        """Record an assisted hit when speculative micro-verification succeeds."""
        if entry_id and entry_id in self.entries:
            self.entries[entry_id]["freq"] += 1
            self.entries[entry_id]["last_accessed"] = datetime.utcnow()
        self._assisted_count += 1
        self._hit_count += 1
        self._save_to_disk()

    def store(self, entry_id: str, query_vec: np.ndarray, response: str,
              citations: list, confidence: float, query: str = "",
              doc_ids: Optional[List[str]] = None):
        if len(self.entries) >= self.max_entries:
            self._evict()
        self.entries[entry_id] = {
            "query": query,
            "vec": query_vec,
            "response": response,
            "citations": citations,
            "confidence": confidence,
            "doc_ids": list(set(doc_ids or [])),
            "freq": 1,
            "last_accessed": datetime.utcnow(),
            "centrality": self._compute_centrality(query_vec),
        }
        self.lsh.add(entry_id, query_vec)
        self._save_to_disk()

    def remove_entry(self, entry_id: str) -> bool:
        """Remove a single cache entry by ID."""
        if entry_id in self.entries:
            self.lsh.remove(entry_id)
            del self.entries[entry_id]
            self._save_to_disk()
            return True
        return False

    def invalidate_by_document_id(self, doc_id: str) -> int:
        """Purge all cache entries tagged with the given document ID."""
        to_remove = [
            eid for eid, e in self.entries.items()
            if doc_id in e.get("doc_ids", [])
        ]
        for eid in to_remove:
            self.lsh.remove(eid)
            del self.entries[eid]
        if to_remove:
            self._save_to_disk()
            print(f"[CACHE INVALIDATION] purged {len(to_remove)} entries for doc_id={doc_id}")
        return len(to_remove)

    def _compute_centrality(self, vec: np.ndarray) -> float:
        ids = list(self.entries.keys())[:50]
        if not ids:
            return 0.5
        sims = [self._cosine(vec, self.entries[i]["vec"]) for i in ids]
        return float(np.mean(sims))

    def _evict(self):
        if not self.entries:
            return
        worst = min(self.entries, key=lambda k: self._rfs_score(self.entries[k]))
        self.lsh.remove(worst)
        del self.entries[worst]
        self._save_to_disk()

    def stats(self) -> dict:
        total = self._hit_count + self._miss_count
        direct_hits = max(0, self._hit_count - self._assisted_count)
        return {
            "total_entries": len(self.entries),
            "max_entries": self.max_entries,
            "utilization_pct": round(len(self.entries) / self.max_entries * 100, 1) if self.max_entries else 0,
            "threshold": self.threshold,
            "direct_threshold": self.direct_threshold,
            "candidate_threshold": self.candidate_threshold,
            "session_hits": self._hit_count,
            "session_direct_hits": direct_hits,
            "session_assisted_hits": self._assisted_count,
            "session_misses": self._miss_count,
            "session_hit_rate_pct": round(self._hit_count / total * 100, 1) if total else 0,
        }

    def clear_all(self):
        self.entries.clear()
        self.lsh.buckets.clear()
        self._hit_count = 0
        self._assisted_count = 0
        self._miss_count = 0
        self._save_to_disk()

    def get_all_entries(self) -> list:
        return sorted([
            {
                "id": eid,
                "query": e.get("query") or "—",
                "response_preview": e["response"][:140] + ("..." if len(e["response"]) > 140 else ""),
                "full_response": e["response"],
                "freq": e.get("freq", 1),
                "doc_ids": e.get("doc_ids", []),
                "citations": e.get("citations", []),
                "confidence": e.get("confidence", 0.0),
                "centrality": round(e.get("centrality", 0.5), 3),
                "last_accessed": e["last_accessed"].isoformat() if isinstance(e["last_accessed"], datetime) else str(e["last_accessed"]),
                "rfs_score": round(self._rfs_score(e), 3),
            }
            for eid, e in self.entries.items()
        ], key=lambda x: x["rfs_score"], reverse=True)