"""Embedding & cross-encoder reranking with offline-safe local fallbacks."""

from functools import lru_cache
import hashlib
import math
import re

import numpy as np

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

EMBEDDING_DIM = 384


def _hashed_ngram_embedding(text: str, dim: int = EMBEDDING_DIM) -> np.ndarray:
    """Deterministic local 384-dim semantic/lexical projection for offline environments."""
    vec = np.zeros(dim, dtype=np.float32)
    tokens = re.findall(r"[a-z0-9₹$]+", text.lower())
    if not tokens:
        return vec
    bigrams = [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]
    for weight, features in ((1.0, tokens), (1.3, bigrams)):
        for feat in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += weight * sign
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return vec


class EmbeddingService:
    """Loads SentenceTransformer when cached/available; otherwise uses deterministic local embeddings."""

    def __init__(self):
        self.settings = get_settings()
        self._st_model = None
        self._reranker = None
        self._tried_load = False

    def _try_load_models(self) -> None:
        if self._tried_load:
            return
        self._tried_load = True
        try:
            from sentence_transformers import CrossEncoder, SentenceTransformer

            self._st_model = SentenceTransformer(
                self.settings.embedding_model_name, local_files_only=True
            )
            self._reranker = CrossEncoder(
                self.settings.reranker_model_name, local_files_only=True
            )
            logger.info("Loaded cached SentenceTransformer and CrossEncoder models.")
        except Exception:
            logger.info("Using deterministic local embedding/reranker fallback (models not locally cached).")

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, EMBEDDING_DIM), dtype=np.float32)
        self._try_load_models()
        if self._st_model is not None:
            embs = self._st_model.encode(texts, normalize_embeddings=True)
            return np.asarray(embs, dtype=np.float32)
        return np.vstack([_hashed_ngram_embedding(t) for t in texts]).astype(np.float32)

    def rerank(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        self._try_load_models()
        if self._reranker is not None:
            pairs = [(query, p) for p in passages]
            scores = self._reranker.predict(pairs)
            return [float(1.0 / (1.0 + math.exp(-float(s)))) for s in scores]

        # Deterministic token-overlap + exact phrase reranker
        q_tokens = set(re.findall(r"[a-z0-9₹$]+", query.lower()))
        q_lower = query.lower()
        scores: list[float] = []
        for p in passages:
            p_lower = p.lower()
            p_tokens = set(re.findall(r"[a-z0-9₹$]+", p_lower))
            overlap = len(q_tokens & p_tokens) / max(1, len(q_tokens))
            phrase_bonus = 0.2 if any(w in p_lower for w in q_lower.split() if len(w) > 4) else 0.0
            scores.append(round(min(0.99, overlap * 0.8 + phrase_bonus), 4))
        return scores


@lru_cache
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService()
