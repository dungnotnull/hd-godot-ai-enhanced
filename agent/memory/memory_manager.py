"""
memory_manager.py — SQLite + FAISS persistent memory for godot-ai-enhanced
Tables: npc_profiles, npc_memories, level_layouts, asset_cache, papers, llm_cost_log, knowledge_hashes
"""

import asyncio
import hashlib
import json
import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import numpy as np

log = logging.getLogger("godot_ai.memory")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS npc_profiles (
    npc_id      TEXT PRIMARY KEY,
    profile_json TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS npc_memories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    npc_id      TEXT NOT NULL,
    memory_text TEXT NOT NULL,
    embedding   BLOB,
    created_at  TEXT NOT NULL,
    FOREIGN KEY (npc_id) REFERENCES npc_profiles(npc_id)
);
CREATE INDEX IF NOT EXISTS idx_npc_memories_npc_id ON npc_memories(npc_id);
CREATE INDEX IF NOT EXISTS idx_npc_memories_created ON npc_memories(created_at);

CREATE TABLE IF NOT EXISTS level_layouts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    layout_hash TEXT UNIQUE NOT NULL,
    layout_json TEXT NOT NULL,
    description TEXT,
    theme       TEXT,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS asset_cache (
    asset_hash  TEXT PRIMARY KEY,
    asset_type  TEXT NOT NULL,
    file_path   TEXT NOT NULL,
    metadata    TEXT,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS papers (
    paper_hash  TEXT PRIMARY KEY,
    paper_json  TEXT NOT NULL,
    published_date TEXT,
    added_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS llm_cost_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    provider    TEXT NOT NULL,
    model       TEXT,
    use_case    TEXT,
    input_tokens  INTEGER,
    output_tokens INTEGER,
    cost_usd    REAL,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_hashes (
    content_hash TEXT PRIMARY KEY,
    source      TEXT,
    title       TEXT,
    added_at    TEXT NOT NULL
);
"""


class MemoryManager:
    def __init__(self, db_path: Path, faiss_path: Path):
        self.db_path = Path(db_path)
        self.faiss_path = Path(faiss_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.faiss_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: Optional[sqlite3.Connection] = None
        self._faiss_index = None
        self._faiss_memory_ids: list[int] = []
        self._lock = asyncio.Lock()

    async def initialize(self):
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA_SQL)
        self._conn.commit()
        await self._load_faiss_index()
        log.info(f"MemoryManager initialized: {self.db_path}")

    async def _load_faiss_index(self):
        try:
            import faiss
            if self.faiss_path.exists():
                self._faiss_index = faiss.read_index(str(self.faiss_path))
                rows = self._conn.execute(
                    "SELECT id FROM npc_memories ORDER BY id"
                ).fetchall()
                self._faiss_memory_ids = [r["id"] for r in rows]
                log.info(f"FAISS index loaded: {self._faiss_index.ntotal} vectors")
            else:
                self._faiss_index = faiss.IndexFlatIP(384)
                log.info("FAISS index created (empty)")
        except ImportError:
            log.warning("faiss-cpu not installed; semantic memory search unavailable")
            self._faiss_index = None

    def _save_faiss_index(self):
        if self._faiss_index is not None:
            try:
                import faiss
                faiss.write_index(self._faiss_index, str(self.faiss_path))
            except Exception as e:
                log.warning(f"Failed to save FAISS index: {e}")

    # ── NPC Profile CRUD ───────────────────────────────────────────────────

    async def upsert_npc_profile(self, npc_id: str, profile: dict):
        async with self._lock:
            now = datetime.utcnow().isoformat()
            self._conn.execute(
                """INSERT INTO npc_profiles (npc_id, profile_json, created_at, updated_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(npc_id) DO UPDATE SET profile_json=excluded.profile_json, updated_at=excluded.updated_at""",
                (npc_id, json.dumps(profile), now, now),
            )
            self._conn.commit()

    async def get_npc_profile(self, npc_id: str) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT profile_json FROM npc_profiles WHERE npc_id = ?", (npc_id,)
        ).fetchone()
        if row:
            return json.loads(row["profile_json"])
        return None

    # ── NPC Memory Operations ──────────────────────────────────────────────

    async def add_npc_memory(self, npc_id: str, memory_text: str, embedding: list[float]):
        async with self._lock:
            now = datetime.utcnow().isoformat()
            emb_blob = np.array(embedding, dtype=np.float32).tobytes()
            cursor = self._conn.execute(
                "INSERT INTO npc_memories (npc_id, memory_text, embedding, created_at) VALUES (?, ?, ?, ?)",
                (npc_id, memory_text, sqlite3.Binary(emb_blob), now),
            )
            self._conn.commit()
            row_id = cursor.lastrowid

            if self._faiss_index is not None:
                vec = np.array([embedding], dtype=np.float32)
                self._faiss_index.add(vec)
                self._faiss_memory_ids.append(row_id)
                self._save_faiss_index()

    async def search_npc_memories(
        self, npc_id: str, query_embedding: np.ndarray, top_k: int = 5
    ) -> list[str]:
        if self._faiss_index is None or self._faiss_index.ntotal == 0:
            return await self.get_recent_npc_memories(npc_id, limit=top_k)

        try:
            query_vec = np.array([query_embedding], dtype=np.float32)
            k = min(top_k * 3, self._faiss_index.ntotal)
            scores, indices = self._faiss_index.search(query_vec, k)

            candidate_ids = []
            for idx, score in zip(indices[0], scores[0]):
                if idx < len(self._faiss_memory_ids) and score > 0.3:
                    candidate_ids.append(self._faiss_memory_ids[idx])

            if not candidate_ids:
                return await self.get_recent_npc_memories(npc_id, limit=top_k)

            placeholders = ",".join("?" * len(candidate_ids))
            rows = self._conn.execute(
                f"SELECT memory_text FROM npc_memories WHERE id IN ({placeholders}) AND npc_id = ? LIMIT ?",
                (*candidate_ids, npc_id, top_k),
            ).fetchall()
            return [r["memory_text"] for r in rows]
        except Exception as e:
            log.warning(f"FAISS search failed: {e}")
            return await self.get_recent_npc_memories(npc_id, limit=top_k)

    async def get_recent_npc_memories(self, npc_id: str, limit: int = 5) -> list[str]:
        rows = self._conn.execute(
            "SELECT memory_text FROM npc_memories WHERE npc_id = ? ORDER BY created_at DESC LIMIT ?",
            (npc_id, limit),
        ).fetchall()
        return [r["memory_text"] for r in rows]

    async def get_npc_memory_count(self, npc_id: str) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) as cnt FROM npc_memories WHERE npc_id = ?", (npc_id,)
        ).fetchone()
        return row["cnt"]

    async def get_oldest_npc_memories(self, npc_id: str, limit: int = 20) -> list[str]:
        rows = self._conn.execute(
            "SELECT memory_text FROM npc_memories WHERE npc_id = ? ORDER BY created_at ASC LIMIT ?",
            (npc_id, limit),
        ).fetchall()
        return [r["memory_text"] for r in rows]

    async def delete_oldest_npc_memories(self, npc_id: str, limit: int = 20):
        async with self._lock:
            self._conn.execute(
                """DELETE FROM npc_memories WHERE id IN (
                   SELECT id FROM npc_memories WHERE npc_id = ? ORDER BY created_at ASC LIMIT ?)""",
                (npc_id, limit),
            )
            self._conn.commit()

    async def consolidate_npc_memories(self, max_per_npc: int = 50):
        npc_ids = [
            r["npc_id"]
            for r in self._conn.execute("SELECT DISTINCT npc_id FROM npc_memories").fetchall()
        ]
        for npc_id in npc_ids:
            count = await self.get_npc_memory_count(npc_id)
            if count > max_per_npc:
                await self.delete_oldest_npc_memories(npc_id, limit=count - max_per_npc)
        await self._rebuild_faiss_index()

    async def _rebuild_faiss_index(self):
        try:
            import faiss
            self._faiss_index = faiss.IndexFlatIP(384)
            self._faiss_memory_ids = []
            rows = self._conn.execute(
                "SELECT id, embedding FROM npc_memories WHERE embedding IS NOT NULL ORDER BY id"
            ).fetchall()
            if rows:
                vecs = np.array([
                    np.frombuffer(r["embedding"], dtype=np.float32)
                    for r in rows
                ])
                self._faiss_index.add(vecs)
                self._faiss_memory_ids = [r["id"] for r in rows]
            self._save_faiss_index()
        except Exception as e:
            log.warning(f"FAISS rebuild failed: {e}")

    # ── Research Papers ────────────────────────────────────────────────────

    async def store_paper(self, paper: dict):
        async with self._lock:
            paper_hash = hashlib.sha256(
                (paper.get("url", "") + paper.get("title", "")).encode()
            ).hexdigest()
            existing = self._conn.execute(
                "SELECT paper_hash FROM papers WHERE paper_hash = ?", (paper_hash,)
            ).fetchone()
            if not existing:
                self._conn.execute(
                    "INSERT INTO papers (paper_hash, paper_json, published_date, added_at) VALUES (?, ?, ?, ?)",
                    (paper_hash, json.dumps(paper), paper.get("published_date", ""), datetime.utcnow().isoformat()),
                )
                self._conn.commit()
                return True
        return False

    async def get_papers_since(self, cutoff_iso: str) -> list[dict]:
        rows = self._conn.execute(
            "SELECT paper_json FROM papers WHERE published_date >= ? ORDER BY published_date DESC",
            (cutoff_iso[:10],),
        ).fetchall()
        return [json.loads(r["paper_json"]) for r in rows]

    # ── Knowledge Hash Dedup ───────────────────────────────────────────────

    async def is_known(self, content_hash: str) -> bool:
        row = self._conn.execute(
            "SELECT content_hash FROM knowledge_hashes WHERE content_hash = ?", (content_hash,)
        ).fetchone()
        return row is not None

    async def mark_known(self, content_hash: str, source: str = "", title: str = ""):
        async with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO knowledge_hashes (content_hash, source, title, added_at) VALUES (?, ?, ?, ?)",
                (content_hash, source, title, datetime.utcnow().isoformat()),
            )
            self._conn.commit()

    # ── LLM Cost Tracking ─────────────────────────────────────────────────

    async def log_llm_cost(
        self, provider: str, model: str, use_case: str,
        input_tokens: int, output_tokens: int, cost_usd: float,
    ):
        async with self._lock:
            self._conn.execute(
                "INSERT INTO llm_cost_log (provider, model, use_case, input_tokens, output_tokens, cost_usd, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (provider, model, use_case, input_tokens, output_tokens, cost_usd, datetime.utcnow().isoformat()),
            )
            self._conn.commit()

    async def get_cost_summary(self, days: int = 30) -> dict:
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
        rows = self._conn.execute(
            """SELECT provider, COUNT(*) as calls, SUM(input_tokens + output_tokens) as tokens,
               SUM(cost_usd) as total_usd
               FROM llm_cost_log WHERE created_at >= ?
               GROUP BY provider""",
            (cutoff,),
        ).fetchall()
        return {
            r["provider"]: {"calls": r["calls"], "tokens": r["tokens"], "total_usd": round(r["total_usd"] or 0, 4)}
            for r in rows
        }

    def close(self):
        self._save_faiss_index()
        if self._conn:
            self._conn.close()
