"""FAISS vector store persisted on disk alongside chunk IDs and metadata."""

import json
from pathlib import Path
from threading import Lock
from typing import Any

import faiss
import numpy as np

from app.core.config import get_settings
from app.rag.embeddings import EMBEDDING_DIM, get_embedding_service
from app.services.storage import get_storage_provider


class FaissVectorStore:
    """Thread-safe FAISS IndexFlatIP store with persisted chunk metadata (local + durable object storage)."""

    def __init__(self, index_dir: str | None = None):
        self._custom_dir = index_dir is not None
        self.index_dir = Path(index_dir or get_settings().vector_index_dir)
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.index_dir / "policies.faiss"
        self.meta_path = self.index_dir / "policies_meta.json"
        self._lock = Lock()
        self.index = faiss.IndexFlatIP(EMBEDDING_DIM)
        self.metadata: list[dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        if not self._custom_dir and (not self.index_path.exists() or not self.meta_path.exists()):
            try:
                storage = get_storage_provider()
                if storage.exists("faiss_index/policies.faiss") and storage.exists("faiss_index/policies_meta.json"):
                    self.index_path.write_bytes(storage.read("faiss_index/policies.faiss"))
                    self.meta_path.write_bytes(storage.read("faiss_index/policies_meta.json"))
            except Exception:
                pass

        if self.index_path.exists() and self.meta_path.exists():
            try:
                self.index = faiss.read_index(str(self.index_path))
                self.metadata = json.loads(self.meta_path.read_text(encoding="utf-8"))
            except Exception:
                self.index = faiss.IndexFlatIP(EMBEDDING_DIM)
                self.metadata = []

    def _save(self) -> None:
        faiss.write_index(self.index, str(self.index_path))
        meta_bytes = json.dumps(self.metadata, ensure_ascii=False, indent=2).encode("utf-8")
        self.meta_path.write_bytes(meta_bytes)
        if not self._custom_dir:
            try:
                storage = get_storage_provider()
                storage.save("faiss_index/policies.faiss", self.index_path.read_bytes())
                storage.save("faiss_index/policies_meta.json", meta_bytes, content_type="application/json")
            except Exception:
                pass

    def add_chunks(self, chunk_records: list[dict[str, Any]]) -> int:
        if not chunk_records:
            return 0
        texts = [c["content"] for c in chunk_records]
        vectors = get_embedding_service().embed_texts(texts)
        with self._lock:
            existing_ids = {m["chunk_id"] for m in self.metadata}
            new_vecs = []
            new_meta = []
            for vec, rec in zip(vectors, chunk_records):
                if rec["chunk_id"] not in existing_ids:
                    new_vecs.append(vec)
                    new_meta.append(rec)
            if new_vecs:
                arr = np.vstack(new_vecs).astype(np.float32)
                self.index.add(arr)
                self.metadata.extend(new_meta)
                self._save()
            return len(new_meta)

    def search(self, query: str, top_k: int = 8, category: str | None = None) -> list[tuple[dict[str, Any], float]]:
        with self._lock:
            if self.index.ntotal == 0:
                return []
            q_vec = get_embedding_service().embed_texts([query])
            fetch_k = min(self.index.ntotal, max(top_k * 3, 20))
            scores, indices = self.index.search(q_vec, fetch_k)
            results: list[tuple[dict[str, Any], float]] = []
            for score, idx in zip(scores[0], indices[0]):
                if idx < 0 or idx >= len(self.metadata):
                    continue
                meta = self.metadata[idx]
                if category and meta.get("category") != category:
                    continue
                results.append((meta, float(score)))
                if len(results) >= top_k:
                    break
            return results

    def reset(self) -> None:
        with self._lock:
            self.index = faiss.IndexFlatIP(EMBEDDING_DIM)
            self.metadata = []
            self._save()


_STORE_CACHE: dict[str, FaissVectorStore] = {}


def get_vector_store(index_dir: str | None = None) -> FaissVectorStore:
    key = str(Path(index_dir or get_settings().vector_index_dir).resolve())
    if key not in _STORE_CACHE:
        _STORE_CACHE[key] = FaissVectorStore(index_dir=key)
    return _STORE_CACHE[key]
